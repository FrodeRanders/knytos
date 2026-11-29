"""Qualify real adaptive-fit startup without whole-emulator shutdown providers."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
NAMES = ("erl_alloc_util", "erl_afit_alloc", "erl_ao_firstfit_alloc", "atom", "hash", "index",
         "erl_global_literals", "erl_init", "erl_alloc")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_afit_start(out, tree, sdk, toolchain, platform, otp_source, pin, strategy_archives=()):
    work = out / "afit-start"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_afit_start.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (n + ".o") for n in NAMES)], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    provenance = {}
    commands = {}
    for name in NAMES:
        relative = "erts/emulator/beam/" + name + ".c"
        source = tree / relative
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = source.read_bytes()
        normalized = []
        for value in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=value, stdout=subprocess.PIPE)
            if result.returncode not in (0, 1): raise SystemExit("Cannot verify constructor source")
            normalized.append(b"\n".join(line.strip() for line in result.stdout.splitlines() if line.strip()))
        if normalized[0] != normalized[1]: raise SystemExit("Constructor patch changed nonnative source: " + name)
        strict = [*flags, "-c", source, "-o", work / (name + ".o")]
        commands[name + "-strict"] = [str(p) for p in strict]
        with (work / (name + "-strict.txt")).open("w") as log:
            subprocess.run(strict, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT, check=True)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(), sha256=digest(source),
            nonnative_preserved=True, byte_identical=base == current, object_sha256=digest(objects / (name + ".o")))
    # The signed C runner additionally enables -Wextra under C11. Check the
    # actual fixture here too, before an expensive full campaign build.
    fixture = [*flags, "-std=c11", "-Wextra", "-c", ROOT / "ports/erts/tests/afit-start.c",
               "-o", work / "fixture.o"]
    commands["fixture-strict"] = [str(p) for p in fixture]
    with (work / "fixture-strict.txt").open("w") as log:
        subprocess.run(fixture, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT, check=True)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#define GET_ERL_AF_ALLOC_IMPL
#include "erl_afit_alloc.h"
static void (*volatile strategy)(void) = erts_afalc_init;
static Allctr_t *(*volatile start)(AFAllctr_t*, AFAllctrInit_t*, AllctrInit_t*) = erts_afalc_start;
static int (*volatile generic)(Allctr_t*, AllctrInit_t*) = erts_alcu_start;
static void (*volatile utility)(AlcUInit_t*) = erts_alcu_init;
int main(void) { return !strategy || !start || !generic || !utility; }
''')
    libraries = [archive,
        Path(platform["native_utils"]["archive_path"]), Path(platform["native_unicode"]["archive_path"]),
        Path(platform["native_early_state"]["archive_path"]),
        Path(platform["native_internal"]["archives"]["reentrant"]["path"]),
        out / "platform/libknytos_erts_clock.a", Path(platform["native_sys_alloc"]["archive_path"]),
        *strategy_archives, sdk / "libknytos_ethread.a"]
    cases = [("consumer", libraries, None)]
    for name, symbol in (("erl_afit_alloc", "erts_afalc_start"), ("erl_alloc_util", "erts_alcu_start"),
                         ("index", "index_put_entry"), ("hash", "hash_put"),
                         ("erl_global_literals", "ERTS_GLOBAL_LIT_EMPTY_TUPLE")):
        partial = work / ("without-" + name + ".a")
        subprocess.run([sdk / "llvm-ar", "rcs", partial,
                        *(objects / (n + ".o") for n in NAMES if n != name)], check=True)
        cases.append((name, [partial, *libraries[1:]], symbol))
    cases.append(("ethread", libraries[:-1], "ethr_fatal_error__"))
    controls = {}
    for label, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (label + ".elf")]
        commands[label] = [str(p) for p in command]
        with (work / (label + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if missing is None:
            if status: raise SystemExit("Real adaptive-fit constructor did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (label + ".txt")).read_text():
                raise SystemExit("Constructor omission did not reject: " + label)
            controls[label] = dict(status=status, diagnostic=diagnostic)
    (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
    spec = importlib.util.spec_from_file_location("afit_start_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Constructor consumer retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p):digest(p) for p in libraries}, source_provenance=provenance,
        negative_controls=controls, sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        full_allocator_executed=False, allocator_stop_executed=False, atom_table_initialized=False,
        include_directories=list(dict.fromkeys(flags[i+1] for i,f in enumerate(flags) if f == "-I")),
        inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (Path(__file__).resolve(),
            ROOT / "ports/erts/tests/afit-start.c", ROOT / "ports/erts/otp-29.1.2-afit-start.patch")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
