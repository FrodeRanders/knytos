"""Qualify actual common thread-progress and thread-queue startup constructors."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_progress_init(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "progress-init"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_progress_init.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, objects / "erl_thr_queue.o"], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name, source, extra in (
            ("progress", tree / "erts/emulator/beam/erl_thr_progress.c", []),
            ("queue", tree / "erts/emulator/beam/erl_thr_queue.c", []),
            ("fixture", ROOT / "ports/erts/tests/progress-init.c", ["-std=c11", "-Wextra"])):
        if run(name + "-strict", [*flags, *extra, "-c", source, "-o", work / (name + ".o")]):
            raise SystemExit("Progress startup strict compilation failed: " + name)

    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_thr_progress.h"
#include "erl_thr_queue.h"
#include "erts_alloc_bootstrap.h"
#include "erts_poll_native.h"
#include "erts_progress_native.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile check_io)(void) = erts_knytos_init_check_io;
static void (*volatile initialize)(void) = erts_knytos_init_progress;
static void (*volatile core)(int,int,int) = erts_thr_progress_init;
static void (*volatile queue)(void) = erts_thr_q_init;
static ErtsThrPrgrDelayHandle (*volatile delay)(void) = erts_thr_progress_unmanaged_delay__;
static void (*volatile resume)(ErtsThrPrgrDelayHandle) = erts_thr_progress_unmanaged_continue__;
static int (*volatile snapshot)(struct erts_knytos_progress_snapshot*) = erts_knytos_progress_snapshot;
int main(void) { return !bootstrap || !check_io || !initialize || !core || !queue || !delay || !resume || !snapshot; }
''')
    libraries = [archive, *(Path(p) for p in platform["native_check_io"]["dependencies_sha256"])]
    early = Path(platform["native_early_state"]["archive_path"])
    bootstrap = Path(platform["native_global_alloc"]["archive_path"])
    io = Path(platform["native_check_io"]["archive_path"])
    cases = [("consumer", libraries, None)]
    for name, omitted, missing in (
            ("queue", archive, "erts_thr_q_init"),
            ("progress", early, "erts_thr_progress_init"),
            ("bootstrap", bootstrap, "erts_knytos_bootstrap_allocators"),
            ("check-io", io, "erts_knytos_init_check_io")):
        cases.append((name, [p for p in libraries if p != omitted], missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("Common progress/queue startup consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Progress startup provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("progress_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Progress startup consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for name in ("erl_thr_progress", "erl_thr_queue"):
        relative = "erts/emulator/beam/" + name + ".c"
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        normalized = []
        for data in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative progress startup source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Progress startup patch changed nonnative source: " + name)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), nonnative_preserved=True,
            object_sha256=digest(objects / (name + ".o")))
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        source_provenance=provenance, common_init_linked=True, common_init_executed=False,
        managed_participants_registered=False, managed_progress_executed=False,
        queue_operations_qualified=False, reclamation_qualified=False,
        include_directories=platform["native_check_io"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_progress_native.h",
            ROOT / "ports/erts/otp-29.1.2-progress-init.patch", ROOT / "ports/erts/tests/progress-init.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
