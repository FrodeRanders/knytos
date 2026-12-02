"""Qualify the complete native value-copy and lookup providers without activation."""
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


def qualify_value_copy(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "value-copy"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_value_copy.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in ("copy","beam_common"))], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name in ("copy", "beam_common", "fixture"):
        source = (ROOT / "ports/erts/tests/value-copy.c" if name=="fixture" else tree / ("erts/emulator/beam/"+name+".c"))
        extra = ["-std=c11", "-Wextra"] if name=="fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native value copy strict compilation failed: "+name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "beam_common.h"
#include "erl_map.h"
#include "erl_bits.h"
#include "erl_term_hashing.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static Uint (*volatile size)(Eterm,erts_literal_area_t*)=size_object_x;
static Eterm (*volatile copy)(Eterm,Uint,Eterm**,ErlOffHeap*,Uint*,erts_literal_area_t*)=copy_struct_x;
static Eterm (*volatile lookup)(Eterm,Eterm)=get_map_element;
static Eterm (*volatile lookup_hash)(Eterm,Eterm,erts_ihash_t)=get_map_element_hash;
static int (*volatile fun)(Eterm,Uint)=is_function2;
static Eterm (*volatile maps)(ErtsHeapFactory*,Eterm*,Eterm*,Uint)=erts_map_from_ks_and_vs;
static Eterm (*volatile bits)(ErtsHeapFactory*,Uint,Uint,byte**)=erts_hfact_new_bitstring;
static void (*volatile factory)(ErtsHeapFactory*,Eterm*,Uint,ErlOffHeap*)=erts_factory_static_init;
static Uint32 (*volatile portable)(Eterm)=make_hash2;
int main(void){return !atoms || !size || !copy || !lookup || !lookup_hash || !fun || !maps || !bits || !factory || !portable;}
''')
    libraries = [archive, *(Path(p) for p in platform["native_code_storage"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("copy.o", "size_object_x"),
            ("beam_common.o", "get_map_element"),
            ("erl_map.o", "erts_map_from_ks_and_vs"),
            ("erl_term_hashing.o", "make_hash2"),
            ("erl_bits.o", "erts_hfact_new_bitstring"),
            ("erl_message.o", "erts_factory_static_init"),
            ("utils.o", "erl_grow_estack"),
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
            raise SystemExit("Missing value-copy omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("value copy consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("value copy provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("value copy consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for name in ("copy", "beam_common"):
        relative="erts/emulator/beam/"+name+".c"
        base=subprocess.check_output(["git","-C",otp_source,"show",pin+":"+relative])
        if (tree/relative).read_bytes()!=base:
            raise SystemExit("Value-copy provider differs from pinned source: "+relative)
        provenance[relative]=dict(sha256=digest(tree/relative),object_sha256=digest(objects/(name+".o")),matches_pin=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_value_copy_linked=True, native_value_copy_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, value_copy_executed=False,port_table_initialized=False,node_tables_initialized=False,
        include_directories=platform["native_code_storage"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/otp-29.1.2-value-copy.patch",
            ROOT / "ports/erts/tests/value-copy.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
