"""Qualify actual common time initialization, clock reads and finite poll deadlines."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_time_core(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "time-core"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_time_core.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, objects / "time.o", objects / "erl_time_sup.o", objects / "erl_hl_timer.o"], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name, source, extra in (
            ("time", tree / "erts/emulator/beam/time.c", []),
            ("supervisor", tree / "erts/emulator/beam/erl_time_sup.c", []),
            ("pools", tree / "erts/emulator/beam/erl_hl_timer.c", []),
            ("poll", tree / "erts/emulator/sys/knytos/erts_poll_native.c", []),
            ("fixture", ROOT / "ports/erts/tests/time-core.c", ["-std=c11", "-Wextra"])):
        if run(name + "-strict", [*flags, *extra, "-c", source, "-o", work / (name + ".o")]):
            raise SystemExit("Native common time strict compilation failed: " + name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_thr_progress.h"
#include "erl_time.h"
#include "erts_poll_native.h"
#include "erts_early_init.h"
#include "erts_time_core.h"
static int (*volatile early)(int*,char**) = erts_knytos_early_init;
static void (*volatile initialize)(int,ErtsTimeWarpMode) = erts_init_time;
static ErtsMonotonicTime (*volatile read_time)(ErtsSchedulerData*) = erts_get_monotonic_time;
static int (*volatile poll)(ErtsPollSet*,ErtsPollResFd*,int*,ErtsThrPrgrData*,ErtsMonotonicTime) = erts_poll_wait;
static int (*volatile snapshot)(struct erts_knytos_time_snapshot*) = erts_knytos_time_snapshot;
int main(void) { return !early || !initialize || !read_time || !poll || !snapshot; }
''')
    libraries = [archive, *(Path(p) for p in platform["native_early_init"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("time.o", "erts_init_time"),
            ("erl_time_sup.o", "erts_get_monotonic_time"),
            ("erl_hl_timer.o", "erts_hl_timer_init"),
            ("erl_sched_spec_pre_alloc.o", "erts_sspa_create"),
            ("erts_poll_native.o", "erts_poll_wait"),
            ("erl_init.o", "erts_knytos_early_init"),
            ("erts_monotonic.o", "erts_os_monotonic_time")):
        selected = []
        found = False
        for index, path in enumerate(libraries):
            if member in members[path]:
                partial = work / f"without-{member}-{index}.a"
                shutil.copyfile(path, partial)
                subprocess.run([sdk / "llvm-ar", "d", partial, member], check=True)
                selected.append(partial)
                found = True
            else:
                selected.append(path)
        if not found:
            raise SystemExit("Missing time-core omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("Common time core consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Common time core provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Common time core consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative in ("erts/emulator/beam/time.c", "erts/emulator/beam/erl_time_sup.c",
                     "erts/emulator/beam/erl_hl_timer.c"):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        normalized = []
        for data in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative common time source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Native time patch changed nonnative source: " + relative)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), object_sha256=digest(objects / Path(relative).with_suffix(".o").name),
            nonnative_preserved=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        common_time_core_linked=True, common_time_core_executed=False,
        managed_participants=False, full_vm_boot=False, correction_refresh_producer=False,
        time_offset_monitors=False, finite_poll_uses_original_erts_deadline=True,
        include_directories=platform["native_early_init"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_time_core.h",
            ROOT / "ports/erts/erts_poll_native.c", ROOT / "ports/erts/otp-29.1.2-time-core.patch",
            ROOT / "ports/erts/tests/time-core.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
