"""Qualify native platform completion and the pinned floating-point module."""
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


def qualify_sys_init(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "sys-init"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_sys_init.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive,
                    objects / "erts_sys_init.o", objects / "sys_float.o"], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name, source, extra in (
            ("float", tree / "erts/emulator/sys/knytos/sys_float.c", []),
            ("adapter", tree / "erts/emulator/sys/knytos/erts_sys_init.c", []),
            ("fixture", ROOT / "ports/erts/tests/sys-init.c", ["-std=c11", "-Wextra"])):
        if run(name + "-strict", [*flags, *extra, "-c", source, "-o", work / (name + ".o")]):
            raise SystemExit("System initialization strict compilation failed: " + name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_alloc_bootstrap.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#include "erts_sys_env.h"
#include "erts_sys_init.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile progress)(void) = erts_knytos_init_progress;
static void (*volatile late)(void) = erts_knytos_late_startup;
static void (*volatile args)(int*,char**) = erl_sys_args;
static void (*volatile init)(void) = erl_sys_init;
static void (*volatile floating)(void) = erts_sys_init_float;
static int (*volatile parse)(char*,double*) = sys_chars_to_double;
static int (*volatile format)(double,char*,size_t,size_t) = sys_double_to_chars_ext;
int main(void) { return !bootstrap || !progress || !late || !args || !init || !floating || !parse || !format; }
''')
    previous = [Path(p) for p in platform["native_sys_env"]["dependencies_sha256"]]
    libraries = [archive, *previous]
    partials = {}
    for name, retained in (("float", "erts_sys_init"), ("adapter", "sys_float")):
        partial = work / ("without-" + name + ".a")
        subprocess.run([sdk / "llvm-ar", "rcs", partial, objects / (retained + ".o")], check=True)
        partials[name] = partial
    cases = [("consumer", libraries, None),
             ("float", [partials["float"], *previous], "erts_sys_init_float"),
             ("adapter", [partials["adapter"], *previous], "erl_sys_init")]
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("Common/native system initialization consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Platform provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("sys_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("System initialization consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    relative = "erts/emulator/sys/unix/sys_float.c"
    staged_relative = "erts/emulator/sys/knytos/sys_float.c"
    base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
    normalized = []
    for data in (base, (tree / staged_relative).read_bytes()):
        result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
        if result.returncode not in (0, 1):
            raise SystemExit("Could not qualify nonnative float source")
        normalized.append(re.sub(rb"\s+", b"", result.stdout))
    if normalized[0] != normalized[1]:
        raise SystemExit("Native float patch changed nonnative source")
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        source_provenance={relative: dict(base_sha256=hashlib.sha256(base).hexdigest(),
            staged_path=staged_relative, sha256=digest(tree / staged_relative), nonnative_preserved=True,
            object_sha256=digest(objects / "sys_float.o"))},
        erl_sys_init_linked=True, erl_sys_init_executed=False, native_float_controls="AArch64 FPCR/FPSR zero with readback",
        managed_participants=False, full_early_init=False, full_vm_boot=False,
        include_directories=platform["native_sys_env"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_sys_init.c", ROOT / "ports/erts/erts_sys_init.h",
            ROOT / "ports/erts/erl_knytos_sys.h",
            ROOT / "ports/erts/otp-29.1.2-sys-init.patch", ROOT / "ports/erts/tests/sys-init.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
