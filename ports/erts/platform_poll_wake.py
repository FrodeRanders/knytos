"""Qualify native interrupt ownership and the actual common local stop path."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_poll_wake(out, tree, sdk, toolchain, platform):
    work = out / "poll-wake"
    work.mkdir()
    obj = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu/erts_poll_wake.o"
    archive = work / "libknytos_erts_poll_wake.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, obj], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}
    for label, source in (("native", tree / "erts/emulator/sys/knytos/erts_poll_wake.c"),
                          ("fixture", ROOT / "ports/erts/tests/poll-wake.c")):
        command = [*flags, "-std=c11", "-Wextra", "-c", source, "-o", work / (label + ".o")]
        commands[label + "-strict"] = [str(p) for p in command]
        with (work / (label + "-strict.txt")).open("w") as log:
            subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT, check=True)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_process.h"
#define GET_ERL_ALLOC_UTIL_IMPL
#include "erl_alloc_util.h"
#include "erl_check_io.h"
#include "erts_poll_wake.h"
static void (*volatile interrupt)(struct erts_poll_thread*,int) = erts_check_io_interrupt;
static int (*volatile init)(struct erts_poll_thread*) = erts_knytos_poll_wake_init;
static int (*volatile close_owner)(struct erts_poll_thread*) = erts_knytos_poll_wake_close;
static int (*volatile wait_owner)(struct erts_poll_thread*,int64_t) = erts_knytos_poll_wake_wait;
static void (*volatile stop)(Allctr_t*) = erts_alcu_stop;
static void (*volatile poke)(ErtsSchedulerSleepInfo*,erts_aint32_t) = erts_sched_finish_poke;
int main(void) { return !interrupt || !init || !close_owner || !wait_owner || !stop || !poke; }
''')
    previous = [Path(p) for p in platform["native_afit_start"]["dependencies_sha256"]]
    libraries = [archive, *previous]
    controls = {}
    for label, selected, missing in (("consumer", libraries, None),
            ("native", previous, "erts_check_io_interrupt"),
            ("common", [archive, *previous[1:]], "erts_alcu_stop"),
            ("ethread", [archive, *previous[:-1]], "ethr_event_init")):
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (label + ".elf")]
        commands[label] = [str(p) for p in command]
        with (work / (label + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if missing is None:
            if status: raise SystemExit("Native interrupt and common stop consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (label + ".txt")).read_text():
                raise SystemExit("Poll-wake omission did not reject: " + label)
            controls[label] = dict(status=status, diagnostic=diagnostic)
    (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
    spec = importlib.util.spec_from_file_location("poll_wake_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Poll-wake consumer retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p):digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        common_source_provenance=platform["native_afit_start"]["source_provenance"]["erts/emulator/beam/erl_alloc_util.c"],
        native_object_sha256=digest(obj), full_allocator_executed=False, full_io_backend=False,
        include_directories=platform["native_afit_start"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (Path(__file__).resolve(),
            ROOT / "ports/erts/tests/poll-wake.c", ROOT / "ports/erts/erts_poll_wake.c",
            ROOT / "ports/erts/erts_poll_wake.h", ROOT / "ports/erts/otp-29.1.2-poll-wake.patch")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
