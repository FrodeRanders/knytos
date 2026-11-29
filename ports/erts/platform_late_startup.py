"""Qualify common CPU fallback, allocator callbacks and late thread startup."""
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


def qualify_late_startup(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "late-startup"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_late_startup.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive,
                    objects / "erl_flxctr.o", objects / "erl_msacc.o"], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name, source, extra in (
            *((name, tree / ("erts/emulator/beam/" + name + ".c"), [])
              for name in ("erl_init", "erl_cpu_topology", "erl_flxctr", "erl_msacc")),
            ("fixture", ROOT / "ports/erts/tests/late-startup.c", ["-std=c11", "-Wextra"]),
            ("capacity-fixture", ROOT / "ports/erts/tests/worker-capacity.c", ["-std=c11", "-Wextra"])):
        if run(name + "-strict", [*flags, *extra, "-c", source, "-o", work / (name + ".o")]):
            raise SystemExit("Late startup strict compilation failed: " + name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_cpu_topology.h"
#include "erl_flxctr.h"
#include "erl_msacc.h"
#include "erts_alloc_bootstrap.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#if !defined(ERTS_ENABLE_MSACC) || ERTS_ENABLE_MSACC != 1
#error "actual disabled-by-default microstate early setup required"
#endif
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile progress)(void) = erts_knytos_init_progress;
static void (*volatile initialize)(void) = erts_knytos_late_startup;
static void (*volatile topology)(int,int*,int,int*,int,int*,int) = erts_early_init_cpu_topology;
static void (*volatile counters)(int) = erts_flxctr_setup;
static void (*volatile microstates)(void) = erts_msacc_early_init;
static int (*volatile late_thread)(ethr_late_init_data*) = ethr_late_init;
static uint32_t (*volatile slot_capacity)(void) = knytos_thread_slot_capacity;
static int (*volatile snapshot)(struct erts_knytos_late_snapshot*) = erts_knytos_late_snapshot;
int main(void) { return !bootstrap || !progress || !initialize || !topology || !counters || !microstates || !late_thread || !snapshot || !slot_capacity; }
''')
    previous = [Path(p) for p in platform["native_progress_init"]["dependencies_sha256"]]
    libraries = [archive, *previous]
    partials = {}
    for name, retained in (("flxctr", "erl_msacc"), ("msacc", "erl_flxctr")):
        partial = work / ("without-" + name + ".a")
        subprocess.run([sdk / "llvm-ar", "rcs", partial, objects / (retained + ".o")], check=True)
        partials[name] = partial
    cpu = Path(platform["native_internal"]["cpu_archive"])
    early = Path(platform["native_early_state"]["archive_path"])
    cases = [("consumer", libraries, None),
             ("flxctr", [partials["flxctr"], *previous], "erts_flxctr_setup"),
             ("msacc", [partials["msacc"], *previous], "erts_msacc_early_init"),
             ("cpu", [p for p in libraries if p != cpu], "erts_early_init_cpu_topology"),
             ("progress", [p for p in libraries if p != early], "erts_knytos_init_progress")]
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("Common late startup consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Late startup provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("late_startup_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Late startup consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for name in ("erl_init", "erl_cpu_topology", "erl_flxctr", "erl_msacc"):
        relative = "erts/emulator/beam/" + name + ".c"
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        normalized = []
        for data in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS", "-UERTS_KNYTOS_CHECK_IO"],
                                    input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative late startup source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Late startup patch changed nonnative source: " + name)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), nonnative_preserved=True,
            object_sha256=digest(objects / (name + ".o")))
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        source_provenance=provenance, common_late_startup_linked=True, common_late_startup_executed=False,
        cpu_discovery="unsupported", cpu_binding=False, managed_participants_registered=False,
        msacc_atoms_or_thread_accounting=False, full_early_init=False,
        include_directories=platform["native_progress_init"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_late_startup.h",
            ROOT / "ports/erts/otp-29.1.2-late-startup.patch", ROOT / "ports/erts/tests/late-startup.c", ROOT / "ports/erts/tests/worker-capacity.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
