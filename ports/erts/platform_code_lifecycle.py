"""Qualify bounded code lifecycle from complete upstream provider modules."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_code_lifecycle(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "code-lifecycle"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_code_lifecycle.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in ("beam_bif_load", "export"))], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name in ("beam_bif_load", "export", "fixture"):
        source = ROOT / "ports/erts/tests/code-lifecycle.c" if name=="fixture" else tree / ("erts/emulator/beam/"+name+".c")
        extra = ["-std=c11", "-Wextra"] if name=="fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native code lifecycle strict compilation failed: "+name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "beam_load.h"
#include "erts_code_lifecycle.h"
static void (*volatile init)(unsigned)=erts_knytos_init_code_lifecycle;
static Uint (*volatile get)(void)=erts_get_outstanding_system_requests_limit;
static Uint (*volatile set)(Uint)=erts_set_outstanding_system_requests_limit;
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
int main(void){return !init || !get || !set || !atoms;}
''')
    libraries = [archive, *(Path(p) for p in platform["native_literal_scan"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("beam_bif_load.o", "erts_knytos_init_code_lifecycle"),
            ("export.o", "erts_knytos_code_exports_begin"),
            ("erl_alloc.o", "erts_allctrs"),
            ("atom.o", "init_atom_table"),
            ("erl_trace.o", "erts_knytos_trace_metadata_ready")):
        selected = []
        found = False
        for index, path in enumerate(libraries):
            if member in members[path]:
                partial = work / f"without-{member}-{index}.a"
                shutil.copyfile(path, partial)
                subprocess.run([sdk / "llvm-ar", "d", partial, member], check=True)
                selected.append(partial)
                found = True
            else:
                selected.append(path)
        if not found:
            raise SystemExit("Missing code-lifecycle omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("code lifecycle consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("code lifecycle provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("code lifecycle consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    # Reconstruct the preceding shared scanner correction before isolating this
    # native-only extension. No private export directory is a build input.
    baseline = work / "baseline"
    relative = "erts/emulator/beam/beam_bif_load.c"
    previous = baseline / relative
    previous.parent.mkdir(parents=True)
    previous.write_bytes(subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative]))
    correction = (ROOT / "ports/erts/otp-29.1.2-literal-scan.patch").read_text().split("--- a/erts/emulator/Makefile.in")[0]
    patch_path = work / "preceding-scanner.patch"
    patch_path.write_text(correction)
    with (work / "preceding-scanner.txt").open("w") as log:
        status = subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input", patch_path], cwd=baseline, stdout=log, stderr=subprocess.STDOUT).returncode
    if status:
        raise SystemExit("Could not reconstruct preceding scanner correction")
    provenance = {}
    for relative in ("erts/emulator/beam/beam_bif_load.c", "erts/emulator/beam/export.c"):
        raw = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        base = previous.read_bytes() if relative.endswith("beam_bif_load.c") else raw
        normalized = []
        for data in (base, (tree / relative).read_bytes()):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative code-lifecycle source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Code-lifecycle extension changed nonnative source: " + relative)
        provenance[relative] = dict(base_sha256=hashlib.sha256(raw).hexdigest(),
            preceding_shared_baseline_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), object_sha256=digest(objects / Path(relative).with_suffix(".o").name),
            staged=relative, nonnative_extension_preserved=True,
            preceding_shared_scanner_correction=relative.endswith("beam_bif_load.c"))
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_code_lifecycle_linked=True, native_code_lifecycle_executed=False,
        code_lifecycle_constructor_executed=False, literal_collector_started=False, active_code_purge=False, literal_gc=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, code_lifecycle_executed=False, memory_accounting_executed=False, signal_transit_accounting=False, opcode_trap_initialized=False, message_delivery=False, dictionary_gc=False, live_process_deletion=False, managed_trace_dispatch=False, trap_exports_initialized=False,
        include_directories=platform["native_literal_scan"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/otp-29.1.2-code-lifecycle.patch", ROOT / "ports/erts/erts_code_lifecycle.h", ROOT / "ports/erts/tests/code-lifecycle.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
