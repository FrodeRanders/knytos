"""Qualify native terminal exit and the actual global-allocator link boundary."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_terminal_exit(out, tree, sdk, toolchain, platform):
    from platform_afit_start import NAMES
    work = out / "terminal-exit"
    work.mkdir()
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}
    for label, source, extra in (
            ("common", tree / "erts/emulator/beam/erl_init.c", []),
            ("fixture", ROOT / "ports/erts/tests/terminal-exit.c", ["-std=c11", "-Wextra"])):
        command = [*flags, *extra, "-c", source, "-o", work / (label + ".o")]
        commands[label + "-strict"] = [str(p) for p in command]
        with (work / (label + "-strict.txt")).open("w") as log:
            subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT, check=True)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_alloc.h"
static void (*volatile initialize)(int*,char**,ErtsAllocInitOpts*) = erts_alloc_init;
static void (*volatile exit_now)(int,const char*,...) = erts_exit;
static void (*volatile flush_exit)(int,char*,...) = erts_flush_exit;
static void (*volatile epilogue)(int) = erts_exit_epilogue;
int main(void) { return !initialize || !exit_now || !flush_exit || !epilogue; }
''')
    libraries = [Path(p) for p in platform["native_alloc_prereqs"]["dependencies_sha256"]]
    common = Path(platform["native_afit_start"]["archive_path"])
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    cases = [("consumer", libraries, None)]
    for name, symbol in (("erl_init", "erts_exit"), ("erl_alloc", "erts_alloc_init")):
        partial = work / ("without-" + name + ".a")
        subprocess.run([sdk / "llvm-ar", "rcs", partial,
                        *(objects / (n + ".o") for n in NAMES if n != name)], check=True)
        cases.append((name, [partial if p == common else p for p in libraries], symbol))
    cases.append(("ethread", libraries[:-1], "knytos_erts_exit_fatal"))
    controls = {}
    for label, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (label + ".elf")]
        commands[label] = [str(p) for p in command]
        with (work / (label + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if missing is None:
            if status: raise SystemExit("Actual global allocator and native exit consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (label + ".txt")).read_text():
                raise SystemExit("Terminal-exit omission did not reject: " + label)
            controls[label] = dict(status=status, diagnostic=diagnostic)
    (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
    spec = importlib.util.spec_from_file_location("terminal_exit_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Terminal-exit consumer retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    symbols = subprocess.check_output([nm, work / "consumer.elf"], text=True)
    names = {line.split()[-1] for line in symbols.splitlines() if line.strip()}
    forbidden = {"sys_tty_reset", "erts_exit_flush_async", "erl_crash_dump_v",
                 "erts_msacc_enabled", "erts_msacc_key", "erts_code_ix_finalize_wait"}
    if names & forbidden:
        raise SystemExit("Terminal consumer retained an unsupported legacy shutdown provider")
    required = {"erts_exit", "erts_flush_exit", "erts_exit_epilogue", "erts_alloc_init",
                "knytos_erts_exit_fatal", "erts_sspa_create", "erts_timer_type_size"}
    if not required <= names:
        raise SystemExit("Terminal consumer did not retain actual common providers")
    (work / "retained-symbols.txt").write_text("\n".join(
        line for line in symbols.splitlines() if line.split()[-1] in required) + "\n")
    result = dict(dependencies_sha256={str(p):digest(p) for p in libraries},
        negative_controls=controls, sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        common_source_provenance=platform["native_afit_start"]["source_provenance"]["erts/emulator/beam/erl_init.c"],
        legacy_shutdown_providers_absent=sorted(forbidden), global_allocator_linked=True,
        global_allocator_executed=False, graceful_shutdown=False,
        include_directories=platform["native_alloc_prereqs"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (Path(__file__).resolve(),
            ROOT / "ports/erts/tests/terminal-exit.c", ROOT / "ports/erts/otp-29.1.2-terminal-exit.patch",
            ROOT / "ports/erts/ethr_diagnostics.c", ROOT / "ports/erts/ethr_diagnostics.h")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
