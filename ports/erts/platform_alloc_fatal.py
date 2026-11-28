"""Qualify real common allocator fatal helpers without emulator shutdown imports."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
TARGET = "aarch64-unknown-knytos"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_alloc_fatal(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "alloc-fatal"
    work.mkdir()
    obj = tree / f"erts/emulator/obj/{TARGET}/opt/emu/erl_alloc.o"
    archive = work / "libknytos_erts_alloc_fatal.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, obj], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    source = tree / "erts/emulator/beam/erl_alloc.c"
    with (work / "strict.txt").open("w") as log:
        subprocess.run([*flags, "-c", source, "-o", work / "strict.o"], cwd=out / "build",
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    # The unmodified preceding allocator demonstrates the actual dependency
    # gate. Keep it separate from the native common object, never as a provider.
    legacy = work / "legacy-allocator.c"
    legacy.write_bytes(subprocess.check_output(["git", "-C", otp_source, "show",
                                                pin + ":erts/emulator/beam/erl_alloc.c"]))
    with (work / "legacy-compile.txt").open("w") as log:
        subprocess.run([*flags, "-c", legacy, "-o", work / "legacy.o"], cwd=out / "build",
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_alloc.h"
#include <stdint.h>
_Static_assert(__builtin_types_compatible_p(ErtsAlcType_t, uint32_t), "allocator type width");
static void (*volatile fatal)(int,int,ErtsAlcType_t,...) = erts_alc_fatal_error;
static void (*volatile alloc)(ErtsAlcType_t,Uint) = erts_alloc_enomem;
static void (*volatile alloc_n)(ErtsAlcType_t,Uint) = erts_alloc_n_enomem;
static void (*volatile resize)(ErtsAlcType_t,void *,Uint) = erts_realloc_enomem;
static void (*volatile resize_n)(ErtsAlcType_t,void *,Uint) = erts_realloc_n_enomem;
static void *(*volatile backend)(ErtsAlcType_t,void *,Uint) = erts_sys_alloc;
int main(void) { return !fatal || !alloc || !alloc_n || !resize || !resize_n || !backend; }
''')
    native = sdk / "libknytos_ethread.a"
    system = Path(platform["native_sys_alloc"]["archive_path"])
    libraries = [archive, native, system]
    controls = {}
    commands = {}
    for label, selected, missing in (("consumer", libraries, None),
            ("common", [native, system], "erts_alloc_enomem"),
            ("diagnostic", [archive, system], "knytos_erts_alloc_fatal"),
            ("system", [archive, native], "erts_sys_alloc"),
            ("legacy", [work / "legacy.o", native, system], "erts_exit")):
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (label + ".elf")]
        commands[label] = [str(p) for p in command]
        with (work / (label + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if missing is None:
            if status: raise SystemExit("Real common allocation fatal helpers did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (label + ".txt")).read_text():
                raise SystemExit("Allocation fatal control did not reject: " + label)
            controls[label] = dict(status=status, diagnostic=diagnostic)
    (work / "link-commands.json").write_text(json.dumps(commands, indent=2) + "\n")
    checker_spec = importlib.util.spec_from_file_location("alloc_fatal_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(checker_spec)
    checker_spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Allocation fatal helpers retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
                  dependencies_sha256={str(p):digest(p) for p in libraries},
                  source_provenance=platform["native_sys_alloc"]["source_provenance"]["erts/emulator/beam/erl_alloc.c"],
                  negative_controls=controls, sdk_weak_imports=imports,
                  consumer_elf_sha256=digest(work / "consumer.elf"), full_allocator_executed=False,
                  include_directories=list(dict.fromkeys(flags[i+1] for i,f in enumerate(flags) if f == "-I")),
                  inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (
                      Path(__file__).resolve(), ROOT / "ports/erts/tests/alloc-fatal.c",
                      ROOT / "ports/erts/otp-29.1.2-alloc-fatal.patch", ROOT / "ports/erts/ethr_diagnostics.c",
                      ROOT / "ports/erts/ethr_diagnostics.h")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
