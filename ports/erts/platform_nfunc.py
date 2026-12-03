"""Qualify pseudo-nfunc helpers from complete upstream provider modules."""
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


def qualify_nfunc(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "nfunc"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_nfunc.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in ("erl_nfunc_sched", "erl_process"))], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    original_source = work / "original.c"
    original_source.write_bytes(subprocess.check_output(["git", "-C", otp_source, "show", pin + ":erts/emulator/beam/erl_nfunc_sched.c"]))
    for name in ("erl_nfunc_sched", "erl_process", "original", "fixture"):
        source = (ROOT / "ports/erts/tests/nfunc.c" if name=="fixture" else original_source if name=="original" else tree / ("erts/emulator/beam/"+name+".c"))
        extra = (["-std=c11", "-Wextra"] if name=="fixture" else
                 ["-Derts_new_proc_nfunc=erts_original_new_proc_nfunc", "-Derts_destroy_nfunc=erts_original_destroy_nfunc",
                  "-Derts_nfunc_schedule=erts_original_nfunc_schedule"] if name=="original" else [])
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native nfunc strict compilation failed: "+name)
    original_archive = work / "libknytos_erts_nfunc_original.a"
    subprocess.run([sdk / "llvm-ar", "rcs", original_archive, work / "original.o"], check=True)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_nfunc_sched.h"
#include "erts_code_lifecycle.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
static ErtsNativeFunc *(*volatile create)(Process*,int)=erts_new_proc_nfunc;
static void (*volatile destroy)(Process*)=erts_destroy_nfunc;
static void (*volatile metadata)(unsigned)=erts_knytos_init_code_lifecycle;
int main(void){return !atoms || !init || !fini || !create || !destroy || !metadata;}
''')
    libraries = [archive, *(Path(p) for p in platform["native_code_lifecycle"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_nfunc_sched.o", "erts_new_proc_nfunc"),
            ("erl_process.o", "erts_init_empty_process"),
            ("erl_alloc.o", "erts_allctrs"),
            ("atom.o", "init_atom_table"),
            ("beam_bif_load.o", "erts_knytos_init_code_lifecycle")):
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
            raise SystemExit("Missing nfunc omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("nfunc helpers consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("nfunc helpers provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("nfunc helpers consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative in ("erts/emulator/beam/erl_nfunc_sched.c", "erts/emulator/beam/erl_process.c", "erts/emulator/beam/erl_nfunc_sched.h"):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        shared = relative.endswith("erl_nfunc_sched.c")
        if not shared:
            normalized = []
            for data in (base, (tree / relative).read_bytes()):
                result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
                if result.returncode not in (0,1):
                    raise SystemExit("Could not qualify nonnative nfunc source")
                normalized.append(re.sub(rb"\s+", b"", result.stdout))
            if normalized[0] != normalized[1]:
                raise SystemExit("Native nfunc patch changed nonnative source: " + relative)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(), sha256=digest(tree / relative),
            staged=relative, shared_correction=shared, nonnative_preserved=not shared)
        if relative.endswith(".c"):
            provenance[relative]["object_sha256"] = digest(objects / Path(relative).with_suffix(".o").name)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries},
        original_dependencies_sha256={str(p): digest(p) for p in [original_archive,*libraries]},
        original_source_sha256=digest(original_source), negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_nfunc_linked=True, native_nfunc_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, inactive_wrapper_executed=False, native_function_scheduled=False, nif_module_cleanup=False, memory_accounting_executed=False, signal_transit_accounting=False, opcode_trap_initialized=False, message_delivery=False, dictionary_gc=False, live_process_deletion=False, managed_trace_dispatch=False, trap_exports_initialized=False,
        include_directories=platform["native_code_lifecycle"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/otp-29.1.2-nfunc.patch", ROOT / "ports/erts/tests/nfunc.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
