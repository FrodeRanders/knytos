"""Qualify the actual common early allocator prefix and native profile owner."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_global_alloc(out, tree, sdk, toolchain, platform, otp_source, pin):
    from platform_afit_start import NAMES
    work = out / "global-alloc"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_alloc_bootstrap.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, objects / "erl_async.o",
                    objects / "erts_alloc_bootstrap.o"], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}
    for label, source, extra in (
            ("async", tree / "erts/emulator/beam/erl_async.c", []),
            ("native", tree / "erts/emulator/sys/knytos/erts_alloc_bootstrap.c", ["-std=c11", "-Wextra"]),
            ("fixture", ROOT / "ports/erts/tests/global-alloc.c", ["-std=c11", "-Wextra"])):
        command = [*flags, *extra, "-c", source, "-o", work / (label + ".o")]
        commands[label + "-strict"] = [str(p) for p in command]
        with (work / (label + "-strict.txt")).open("w") as log:
            subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT, check=True)
    relative = "erts/emulator/beam/erl_async.c"
    base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
    if base != (tree / relative).read_bytes():
        raise SystemExit("Async configuration provider changed from the pin")
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_alloc.h"
#include "erl_sched_spec_pre_alloc.h"
#include "erts_alloc_bootstrap.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static int (*volatile prefix)(int*,char**) = erts_knytos_early_allocator_prefix;
static void (*volatile initialize)(int*,char**,ErtsAllocInitOpts*) = erts_alloc_init;
static erts_sspa_data_t *(*volatile preallocate)(size_t,int,int,const char*) = erts_sspa_create;
int main(void) { return !bootstrap || !prefix || !initialize || !preallocate; }
''')
    pre_init = out / "pre-init/libknytos_erts_pre_init.a"
    cpu = Path(platform["native_internal"]["cpu_archive"])
    libraries = [archive, *(Path(p) for p in platform["native_terminal_exit"]["dependencies_sha256"]), pre_init, cpu]
    cases = [("consumer", libraries, None)]
    for name, member, symbol in (("native", "erl_async", "erts_knytos_bootstrap_allocators"),
                                  ("async", "erts_alloc_bootstrap", "erts_async_max_threads")):
        partial = work / ("without-" + name + ".a")
        subprocess.run([sdk / "llvm-ar", "rcs", partial, objects / (member + ".o")], check=True)
        cases.append((name, [partial, *libraries[1:]], symbol))
    common = Path(platform["native_afit_start"]["archive_path"])
    partial = work / "without-init.a"
    subprocess.run([sdk / "llvm-ar", "rcs", partial,
                    *(objects / (n + ".o") for n in NAMES if n != "erl_init")], check=True)
    cases.append(("common", [partial if p == common else p for p in libraries], "erts_knytos_early_allocator_prefix"))
    cases.append(("pre-init", [p for p in libraries if p != pre_init], "erts_sys_pre_init"))
    cases.append(("cpu", [p for p in libraries if p != cpu], "erts_pre_early_init_cpu_topology"))
    controls = {}
    for label, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (label + ".elf")]
        commands[label] = [str(p) for p in command]
        with (work / (label + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if missing is None:
            if status: raise SystemExit("Real early/global allocator bootstrap did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (label + ".txt")).read_text():
                raise SystemExit("Global allocator omission did not reject: " + label)
            controls[label] = dict(status=status, diagnostic=diagnostic)
    (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
    spec = importlib.util.spec_from_file_location("global_alloc_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Global allocator consumer retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p):digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        source_provenance={p: platform["native_afit_start"]["source_provenance"][p]
                           for p in ("erts/emulator/beam/erl_init.c", "erts/emulator/beam/erl_alloc.c")},
        async_byte_identical=True, scheduler_threads_started=False, full_early_init=False,
        include_directories=platform["native_terminal_exit"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (Path(__file__).resolve(),
            ROOT / "ports/erts/tests/global-alloc.c", ROOT / "ports/erts/otp-29.1.2-global-alloc.patch",
            ROOT / "ports/erts/erts_alloc_bootstrap.c", ROOT / "ports/erts/erts_alloc_bootstrap.h")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
