"""Qualify pseudo-process values from complete upstream provider modules."""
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


def qualify_process_values(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "process-values"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_process_values.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in ("erl_process","erl_process_dict","erl_bif_op","erl_bif_guard"))], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name in ("erl_process", "erl_process_dict", "erl_bif_op", "erl_bif_guard", "fixture"):
        source = ROOT / "ports/erts/tests/process-values.c" if name=="fixture" else tree / ("erts/emulator/beam/"+name+".c")
        extra = ["-std=c11", "-Wextra"] if name=="fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native process values strict compilation failed: "+name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "bif.h"
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
static Eterm (*volatile get)(Process*,Eterm)=erts_pd_hash_get;
static Eterm (*volatile put)(Process*,Eterm*,ErtsCodePtr)=put_2;
static Eterm (*volatile keys)(Process*,Eterm*,ErtsCodePtr)=get_keys_0;
static Eterm (*volatile erase)(Process*,Eterm*,ErtsCodePtr)=erase_1;
static Eterm (*volatile fun)(Process*,Eterm,Eterm)=erl_is_function;
static Eterm (*volatile length)(Process*,Eterm*)=erts_trapping_length_1;
int main(void){return !init || !fini || !get || !put || !keys || !erase || !fun || !length;}
''')
    libraries = [archive, *(Path(p) for p in platform["native_trace_metadata"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_process.o", "erts_init_empty_process"),
            ("erl_process_dict.o", "put_2"),
            ("erl_bif_op.o", "erl_is_function"),
            ("erl_bif_guard.o", "erts_trapping_length_1"),
            ("erl_process_lock.o", "erts_proc_lock_init")):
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
            raise SystemExit("Missing process-values omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("process values consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("process values provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("process values consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative in ("erts/emulator/beam/erl_process.c", "erts/emulator/beam/erl_process_dict.c", "erts/emulator/beam/erl_bif_op.c", "erts/emulator/beam/erl_bif_guard.c"):
        staged = relative
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / staged).read_bytes()
        normalized = []
        for data in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative process values source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Native process values patch changed nonnative source: " + relative)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / staged), object_sha256=digest(objects / Path(staged).with_suffix(".o").name), staged=staged,
            nonnative_preserved=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_process_values_linked=True, native_process_values_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, pseudo_process_executed=False, dictionary_gc=False, live_process_deletion=False, managed_trace_dispatch=False, trap_exports_initialized=False,
        include_directories=platform["native_trace_metadata"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/otp-29.1.2-process-values.patch", ROOT / "ports/erts/tests/process-values.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
