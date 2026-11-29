"""Qualify the common byte environment and native system-argument adapter."""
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


def qualify_sys_env(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "sys-env"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_sys_env.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive,
                    objects / "erl_osenv.o", objects / "erts_sys_env.o"], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name, source, extra in (
            ("common", tree / "erts/emulator/sys/common/erl_osenv.c", []),
            ("adapter", tree / "erts/emulator/sys/knytos/erts_sys_env.c", []),
            ("fixture", ROOT / "ports/erts/tests/sys-env.c", ["-std=c11", "-Wextra"])):
        if run(name + "-strict", [*flags, *extra, "-c", source, "-o", work / (name + ".o")]):
            raise SystemExit("System environment strict compilation failed: " + name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#include "erts_sys_env.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile progress)(void) = erts_knytos_init_progress;
static void (*volatile late)(void) = erts_knytos_late_startup;
static void (*volatile args)(int*,char**) = erl_sys_args;
static void (*volatile init)(void) = erts_sys_env_init;
static void (*volatile clear)(erts_osenv_t*) = erts_osenv_clear;
static void (*volatile merge)(erts_osenv_t*,const erts_osenv_t*,int) = erts_osenv_merge;
static int (*volatile put)(erts_osenv_t*,const erts_osenv_data_t*,const erts_osenv_data_t*) = erts_osenv_put_native;
static int (*volatile get)(const erts_osenv_t*,const erts_osenv_data_t*,erts_osenv_data_t*) = erts_osenv_get_native;
static int (*volatile unset)(erts_osenv_t*,const erts_osenv_data_t*) = erts_osenv_unset_native;
static int (*volatile global_put)(char*,char*) = erts_sys_explicit_8bit_putenv;
static int (*volatile global_get)(char*,char*,size_t*) = erts_sys_explicit_8bit_getenv;
static int (*volatile host_get)(const char*,char*,size_t*) = erts_sys_explicit_host_getenv;
static const erts_osenv_t *(*volatile rlock)(void) = erts_sys_rlock_global_osenv;
static erts_osenv_t *(*volatile rwlock)(void) = erts_sys_rwlock_global_osenv;
static void (*volatile runlock)(void) = erts_sys_runlock_global_osenv;
static void (*volatile rwunlock)(void) = erts_sys_rwunlock_global_osenv;
int main(void) { return !bootstrap || !progress || !late || !args || !init || !clear || !merge || !put || !get || !unset || !global_put || !global_get || !host_get || !rlock || !rwlock || !runlock || !rwunlock; }
''')
    previous = [Path(p) for p in platform["native_late_startup"]["dependencies_sha256"]]
    libraries = [archive, *previous]
    partials = {}
    for name, retained in (("common", "erts_sys_env"), ("adapter", "erl_osenv")):
        partial = work / ("without-" + name + ".a")
        subprocess.run([sdk / "llvm-ar", "rcs", partial, objects / (retained + ".o")], check=True)
        partials[name] = partial
    cases = [("consumer", libraries, None),
             ("common", [partials["common"], *previous], "erts_osenv_init"),
             ("adapter", [partials["adapter"], *previous], "erl_sys_args")]
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("Common/native system environment consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Environment provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("sys_env_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("System environment consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    relative = "erts/emulator/sys/common/erl_osenv.c"
    base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
    normalized = []
    for data in (base, (tree / relative).read_bytes()):
        result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
        if result.returncode not in (0, 1):
            raise SystemExit("Could not qualify nonnative environment source")
        normalized.append(re.sub(rb"\s+", b"", result.stdout))
    if normalized[0] != normalized[1]:
        raise SystemExit("Native environment patch changed nonnative common source")
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        source_provenance={relative: dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), nonnative_preserved=True,
            object_sha256=digest(objects / "erl_osenv.o"))},
        common_environment_linked=True, common_environment_executed=False,
        initial_environment="validated signed env manifest; empty when absent", term_conversion=False,
        erl_sys_init=False, full_early_init=False,
        include_directories=platform["native_late_startup"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_sys_env.c", ROOT / "ports/erts/erts_sys_env.h",
            ROOT / "ports/erts/otp-29.1.2-sys-env.patch", ROOT / "ports/erts/tests/sys-env.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
