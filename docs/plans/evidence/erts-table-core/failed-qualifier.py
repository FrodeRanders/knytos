"""Qualify the complete native VM table constructors without activation."""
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


def qualify_table_core(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "table-core"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_table_core.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in ("export","erl_record","module","register"))], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name in ("export", "erl_record", "module", "register", "erl_message", "index", "erl_init", "fixture"):
        source = (ROOT / "ports/erts/tests/table-core.c" if name=="fixture" else
                  tree / ("erts/emulator/beam/"+name+".c"))
        extra = ["-std=c11", "-Wextra"] if name=="fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native table core strict compilation failed: "+name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "export.h"
#include "module.h"
#include "erl_record.h"
#include "erl_message.h"
#include "erts_table_core.h"
extern const Export *erts_find_export_entry(Eterm,Eterm,unsigned,ErtsCodeIndex);
extern const ErtsRecordEntry *erts_record_find_entry(Eterm,Eterm,ErtsCodeIndex);
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static void (*volatile init)(void)=erts_knytos_init_table_core;
static const Export *(*volatile export_lookup)(Eterm,Eterm,unsigned,ErtsCodeIndex)=erts_find_export_entry;
static const ErtsRecordEntry *(*volatile rec)(Eterm,Eterm,ErtsCodeIndex)=erts_record_find_entry;
static Module *(*volatile mod)(Eterm,ErtsCodeIndex)=erts_get_module;
static void *(*volatile msg)(void)=erts_alloc_message_ref;
static void (*volatile freemsg)(void*)=erts_free_message_ref;
int main(void){return !atoms || !init || !export_lookup || !rec || !mod || !msg || !freemsg;}
''')
    libraries = [archive, *(Path(p) for p in platform["native_atom_core"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("export.o", "init_export_table"),
            ("erl_record.o", "erts_record_init_table"),
            ("module.o", "init_module_table"),
            ("register.o", "init_register_table"),
            ("erl_message.o", "init_message"),
            ("erl_init.o", "erts_knytos_init_table_core"),
            ("index.o", "erts_index_init"),
            ("hash.o", "hash_init"),
            ("ethr_rwmutex.o", "ethr_rwmutex_init_opt"),
            ("erl_sched_spec_pre_alloc.o", "erts_sspa_create"),
            ("atom.o", "init_atom_table")):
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
            raise SystemExit("Missing table-core omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("Table core consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Table core provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Table core consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative in ("erts/emulator/beam/export.c", "erts/emulator/beam/erl_record.c",
                     "erts/emulator/beam/module.c", "erts/emulator/beam/register.c",
                     "erts/emulator/beam/erl_message.c", "erts/emulator/beam/index.c", "erts/emulator/beam/erl_init.c"):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        normalized = []
        for data in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative Table core source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Native table patch changed nonnative source: " + relative)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), object_sha256=digest(objects / Path(relative).with_suffix(".o").name),
            nonnative_preserved=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_table_core_linked=True, native_table_core_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, vm_tables_initialized=False,
        include_directories=platform["native_atom_core"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_table_core.h",
            ROOT / "ports/erts/otp-29.1.2-table-core.patch", ROOT / "ports/erts/tests/table-core.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
