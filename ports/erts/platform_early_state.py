"""Qualify actual term, thread-progress and process early initialization."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
TARGET = "aarch64-unknown-knytos"
NAMES = ("erl_term", "erl_thr_progress", "erl_process")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_early_state(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "early-state"
    work.mkdir()
    objects = tree / f"erts/emulator/obj/{TARGET}/opt/emu"
    archive = work / "libknytos_erts_early_state.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (n + ".o") for n in NAMES)], check=True)
    partials = {}
    for name in NAMES:
        partial = work / ("without-" + name + ".a")
        subprocess.run([sdk / "llvm-ar", "rcs", partial,
                        *(objects / (n + ".o") for n in NAMES if n != name)], check=True)
        partials[name] = partial
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_thr_progress.h"
static void (*volatile term)(void) = erts_term_init;
static void (*volatile progress)(void) = erts_thr_progress_pre_init;
static void (*volatile process)(void) = erts_pre_init_process;
static ErtsThrPrgrData *(*volatile progress_data)(void) = erts_thr_progress_data;
static ErtsSchedulerData *(*volatile scheduler_data)(void) = erts_get_scheduler_data;
int main(void) { return !term || !progress || !process || !progress_data || !scheduler_data; }
''')
    fatal = Path(platform["native_alcu_init"]["archive_path"])
    native = sdk / "libknytos_ethread.a"
    libraries = [archive, fatal, native]
    controls = {}
    commands = {}
    cases = [("consumer", libraries, None)]
    for name, symbol in zip(NAMES, ("erts_term_init", "erts_thr_progress_pre_init", "erts_pre_init_process")):
        cases.append((name, [partials[name], fatal, native], symbol))
    cases.extend((("fatal", [archive, native], "erts_thr_fatal_error"),
                  ("ethread", [archive, fatal], "ethr_tsd_key_create")))
    for label, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (label + ".elf")]
        commands[label] = [str(p) for p in command]
        with (work / (label + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if missing is None:
            if status: raise SystemExit("Common early-state consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (label + ".txt")).read_text():
                raise SystemExit("Common early-state omission did not reject: " + label)
            controls[label] = dict(status=status, diagnostic=diagnostic)
    (work / "link-commands.json").write_text(json.dumps(commands, indent=2) + "\n")
    checker_spec = importlib.util.spec_from_file_location("early_state_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(checker_spec)
    checker_spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Early-state consumer retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for name in NAMES:
        relative = "erts/emulator/beam/" + name + ".c"
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        if name == "erl_term" and base != current:
            raise SystemExit("Term initialization source changed from pin")
        normalized = []
        for source in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=source, stdout=subprocess.PIPE)
            if result.returncode not in (0, 1): raise SystemExit("Cannot verify early-state source")
            normalized.append(b"\n".join(line.strip() for line in result.stdout.splitlines() if line.strip()))
        if normalized[0] != normalized[1]: raise SystemExit("Early-state patch changed nonnative source: " + name)
        with (work / (name + "-strict.txt")).open("w") as log:
            subprocess.run([*flags, "-c", tree / relative, "-o", work / (name + ".o")], cwd=out / "build",
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(), sha256=digest(tree / relative),
                                   nonnative_preserved=True, byte_identical=base == current,
                                   object_sha256=digest(objects / (name + ".o")))
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
                  dependencies_sha256={str(p):digest(p) for p in libraries}, source_provenance=provenance,
                  negative_controls=controls, sdk_weak_imports=imports,
                  consumer_elf_sha256=digest(work / "consumer.elf"), full_allocator_executed=False,
                  managed_progress_executed=False, scheduler_created=False,
                  include_directories=list(dict.fromkeys(flags[i+1] for i,f in enumerate(flags) if f == "-I")),
                  inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (
                      Path(__file__).resolve(), ROOT / "ports/erts/tests/early-state.c",
                      ROOT / "ports/erts/otp-29.1.2-early-state.patch")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
