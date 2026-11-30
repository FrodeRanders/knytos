"""Qualify the guarded native early_init call chain and real tail data providers."""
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


def qualify_early_init(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "early-init"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_early_init.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, objects / "erl_db.o", objects / "dist.o"], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name, source, extra in (
            ("early", tree / "erts/emulator/beam/erl_init.c", []),
            ("io", tree / "erts/emulator/sys/common/erl_check_io.c", []),
            ("ets", tree / "erts/emulator/beam/erl_db.c", []),
            ("distribution", tree / "erts/emulator/beam/dist.c", []),
            ("profile", tree / "erts/emulator/sys/knytos/erts_alloc_bootstrap.c", []),
            ("fixture", ROOT / "ports/erts/tests/early-init.c", ["-std=c11", "-Wextra"])):
        if run(name + "-strict", [*flags, *extra, "-c", source, "-o", work / (name + ".o")]):
            raise SystemExit("Integrated early initialization strict compilation failed: " + name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_db.h"
#include "dist.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
static int (*volatile initialize)(int*,char**) = erts_knytos_early_init;
static int (*volatile snapshot)(struct erts_knytos_early_snapshot*) = erts_knytos_early_snapshot;
static const char *const *(*volatile profile)(unsigned*) = erts_knytos_early_profile;
int main(void) { return !initialize || !snapshot || !profile || erts_ets_realloc_always_moves
    || erts_ets_always_compress || !erts_dist_buf_busy_limit; }
''')
    libraries = [archive, *(Path(p) for p in platform["native_sys_init"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_db.o", "erts_ets_realloc_always_moves"),
            ("dist.o", "erts_dist_buf_busy_limit"),
            ("erl_init.o", "erts_knytos_early_init"),
            ("erts_alloc_bootstrap.o", "erts_knytos_early_profile"),
            ("erl_check_io.o", "erts_init_check_io"),
            ("erl_thr_progress.o", "erts_thr_progress_init"),
            ("erl_thr_queue.o", "erts_thr_q_init"),
            ("erts_sys_env.o", "erl_sys_args"),
            ("erts_sys_init.o", "erl_sys_init"),
            ("erl_msacc.o", "erts_msacc_early_init")):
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
            raise SystemExit("Missing omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("Integrated early initialization consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Integrated startup provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Integrated startup consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative in ("erts/emulator/beam/erl_init.c", "erts/emulator/sys/common/erl_check_io.c",
                     "erts/emulator/beam/erl_db.c", "erts/emulator/beam/dist.c"):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        if relative.endswith(("erl_db.c", "dist.c")):
            if base != current:
                raise SystemExit("Native startup changed common data provider: " + relative)
            preserved = dict(byte_identical_to_pin=True)
        else:
            normalized = []
            for data in (base, current):
                result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
                if result.returncode not in (0, 1):
                    raise SystemExit("Could not qualify nonnative startup source")
                normalized.append(re.sub(rb"\s+", b"", result.stdout))
            if normalized[0] != normalized[1]:
                raise SystemExit("Native startup patch changed nonnative source: " + relative)
            preserved = dict(nonnative_preserved=True)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), object_sha256=digest(objects / Path(relative).with_suffix(".o").name),
            **preserved)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        integrated_native_early_init_linked=True, integrated_native_early_init_executed=False,
        managed_participants=False, full_vm_boot=False, cpu_discovery="original unavailable result retained",
        include_directories=platform["native_sys_init"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_early_init.h",
            ROOT / "ports/erts/erts_alloc_bootstrap.c", ROOT / "ports/erts/erts_alloc_bootstrap.h",
            ROOT / "ports/erts/otp-29.1.2-early-init.patch", ROOT / "ports/erts/tests/early-init.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
