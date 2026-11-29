"""Qualify common allocator strategies and remaining data dependencies."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
NAMES = ("erl_bestfit_alloc", "erl_goodfit_alloc", "erl_hl_timer", "erl_sched_spec_pre_alloc")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare_archive(out, tree, sdk):
    work = out / "alloc-prereqs"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_alloc_prereqs.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (n + ".o") for n in NAMES)], check=True)
    return archive


def qualify_alloc_prereqs(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "alloc-prereqs"
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_alloc_prereqs.a"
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
            if result.returncode not in (0, 1): raise SystemExit("Cannot verify allocator prerequisite source")
            normalized.append(b"\n".join(line.strip() for line in result.stdout.splitlines() if line.strip()))
        if normalized[0] != normalized[1]: raise SystemExit("Allocator prerequisite patch changed nonnative source: " + name)
        strict = [*flags, "-c", source, "-o", work / (name + ".o")]
        commands[name + "-strict"] = [str(p) for p in strict]
        with (work / (name + "-strict.txt")).open("w") as log:
            subprocess.run(strict, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT, check=True)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(), sha256=digest(source),
            nonnative_preserved=True, byte_identical=base == current, object_sha256=digest(objects / (name + ".o")))
    # The signed C runner additionally enables -Wextra under C11. Check the
    # actual fixture here too, before an expensive full campaign build.
    fixture = [*flags, "-std=c11", "-Wextra", "-c", ROOT / "ports/erts/tests/alloc-prereqs.c",
               "-o", work / "fixture.o"]
    commands["fixture-strict"] = [str(p) for p in fixture]
    with (work / "fixture-strict.txt").open("w") as log:
        subprocess.run(fixture, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT, check=True)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#define GET_ERL_BF_ALLOC_IMPL
#include "erl_bestfit_alloc.h"
#define GET_ERL_GF_ALLOC_IMPL
#include "erl_goodfit_alloc.h"
#include "erl_hl_timer.h"
#include "erl_sched_spec_pre_alloc.h"
static Allctr_t *(*volatile best)(BFAllctr_t*,BFAllctrInit_t*,AllctrInit_t*) = erts_bfalc_start;
static Allctr_t *(*volatile good)(GFAllctr_t*,GFAllctrInit_t*,AllctrInit_t*) = erts_gfalc_start;
static void (*volatile stop)(Allctr_t*) = erts_alcu_stop;
static size_t (*volatile timer_size)(ErtsAlcType_t) = erts_timer_type_size;
static erts_sspa_data_t *(*volatile preallocate)(size_t,int,int,const char*) = erts_sspa_create;
int main(void) { return !best || !good || !stop || !timer_size || !preallocate; }
''')
    previous = [Path(p) for p in platform["native_block_alloc"]["dependencies_sha256"] if Path(p) != archive]
    libraries = [archive, *previous]
    cases = [("consumer", libraries, None)]
    for name, symbol in (("erl_bestfit_alloc", "erts_bfalc_start"), ("erl_goodfit_alloc", "erts_gfalc_start"),
                         ("erl_hl_timer", "erts_timer_type_size"), ("erl_sched_spec_pre_alloc", "erts_sspa_create")):
        partial = work / ("without-" + name + ".a")
        subprocess.run([sdk / "llvm-ar", "rcs", partial,
                        *(objects / (n + ".o") for n in NAMES if n != name)], check=True)
        cases.append((name, [partial, *previous], symbol))
    controls = {}
    for label, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (label + ".elf")]
        commands[label] = [str(p) for p in command]
        with (work / (label + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if missing is None:
            if status: raise SystemExit("Real common allocator prerequisites did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (label + ".txt")).read_text():
                raise SystemExit("Allocator prerequisite omission did not reject: " + label)
            controls[label] = dict(status=status, diagnostic=diagnostic)
    (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
    spec = importlib.util.spec_from_file_location("alloc_prereqs_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Allocator prerequisite consumer retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p):digest(p) for p in libraries}, source_provenance=provenance,
        negative_controls=controls, sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        full_allocator_executed=False, nif_initialized=False, common_time_initialized=False, scheduler_preallocator_executed=False,
        include_directories=list(dict.fromkeys(flags[i+1] for i,f in enumerate(flags) if f == "-I")),
        inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (Path(__file__).resolve(),
            ROOT / "ports/erts/tests/alloc-prereqs.c", ROOT / "ports/erts/otp-29.1.2-alloc-prereqs.patch",
            ROOT / "ports/erts/platform_afit_start.py")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
