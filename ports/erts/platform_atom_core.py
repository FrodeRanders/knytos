"""Qualify the complete native atom-core core constructor without activation."""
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


def qualify_atom_core(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "atom-core"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_atom_core.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in ("atom","erl_atom_table","erl_bits","erl_message"))], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name in ("atom", "erl_bits", "erl_message", "index", "erl_atom_table", "fixture"):
        source = (ROOT / "ports/erts/tests/atom-core.c" if name=="fixture" else
                  tree / ("erts/emulator/aarch64-unknown-knytos/opt/emu/erl_atom_table.c" if name=="erl_atom_table" else
                          "erts/emulator/beam/"+name+".c"))
        extra = ["-std=c11", "-Wextra"] if name=="fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native atom core strict compilation failed: "+name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_atom_core.h"
#include "atom.h"
#include "erl_bits.h"
static int (*volatile early)(int*,char**) = erts_knytos_early_init;
static void (*volatile foundation)(void) = erts_knytos_init_vm_foundation;
static void (*volatile process)(int,int,int) = erts_knytos_init_process_core;
static void (*volatile atoms)(void) = init_atom_table;
static Eterm (*volatile put)(const byte*,Sint,ErtsAtomEncoding,int) = erts_atom_put;
static int (*volatile get)(const char*,Uint,Eterm*,ErtsAtomEncoding) = erts_atom_get;
static Eterm (*volatile binary)(ErtsHeapFactory*,Uint,Uint,const byte*) = erts_hfact_new_binary_from_data;
static int (*volatile snapshot)(struct erts_knytos_atom_snapshot*) = erts_knytos_atom_core_snapshot;
int main(void) { return !early || !foundation || !process || !atoms || !put || !get || !binary || !snapshot; }
''')
    libraries = [archive, *(Path(p) for p in platform["native_code_foundation"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("atom.o", "init_atom_table"),
            ("erl_atom_table.o", "erl_atom_names"),
            ("erl_bits.o", "erts_hfact_new_binary_from_data"),
            ("erl_message.o", "erts_factory_static_init"),
            ("erl_global_literals.o", "erts_global_literal_allocate"),
            ("index.o", "erts_index_init"),
            ("hash.o", "hash_init"),
            ("ethr_rwmutex.o", "ethr_rwmutex_init_opt"),
            ("erl_unicode.o", "erts_analyze_utf8_x")):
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
            raise SystemExit("Missing atom-core omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("Atom core consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Atom core provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Atom core consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative in ("erts/emulator/beam/atom.c", "erts/emulator/beam/erl_bits.c",
                     "erts/emulator/beam/erl_message.c", "erts/emulator/beam/index.c"):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        normalized = []
        for data in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative Atom core source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Native scheduler patch changed nonnative source: " + relative)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), object_sha256=digest(objects / Path(relative).with_suffix(".o").name),
            nonnative_preserved=True)
    relative = "erts/emulator/beam/erl_message.h"
    base = subprocess.check_output(["git","-C",otp_source,"show",pin+":"+relative])
    current = (tree / relative).read_bytes()
    normalized = []
    for data in (base,current):
        output = subprocess.run(["unifdef","-UERTS_KNYTOS"],input=data,capture_output=True)
        if output.returncode not in (0,1):raise SystemExit("Could not qualify factory header")
        normalized.append(re.sub(rb"\s+",b"",output.stdout))
    if normalized[0]!=normalized[1]:raise SystemExit("Native factory changed nonnative header")
    factory_header = dict(base_sha256=hashlib.sha256(base).hexdigest(),sha256=hashlib.sha256(current).hexdigest(),nonnative_preserved=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,factory_header_provenance=factory_header,
        generated_atom_table_sha256=digest(tree / "erts/emulator/aarch64-unknown-knytos/opt/emu/erl_atom_table.c"),
        native_atom_core_linked=True, native_atom_core_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, atom_table_initialized=False,
        include_directories=platform["native_code_foundation"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_atom_core.h",
            ROOT / "ports/erts/otp-29.1.2-atom-core.patch", ROOT / "ports/erts/tests/atom-core.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
