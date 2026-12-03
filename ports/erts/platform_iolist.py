"""Qualify pseudo-iolist helpers from complete upstream provider modules."""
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


def qualify_iolist(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "iolist"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_iolist.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in ("erl_iolist",))], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    original_source = work / "original.c"
    original_source.write_bytes(subprocess.check_output(["git", "-C", otp_source, "show", pin + ":erts/emulator/beam/erl_iolist.c"]))
    for name in ("erl_iolist", "original", "fixture"):
        source = (ROOT / "ports/erts/tests/iolist.c" if name=="fixture" else original_source if name=="original" else tree / "erts/emulator/beam/erl_iolist.c")
        extra = ["-std=c11", "-Wextra"] if name=="fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native iolist strict compilation failed: "+name)
    original_archive = work / "libknytos_erts_iolist_original.a"
    subprocess.run([sdk / "llvm-ar", "rcs", original_archive, work / "original.o"], check=True)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_iolist.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static int (*volatile size)(Eterm,ErlDrvSizeT*)=erts_iolist_size;
static ErlDrvSizeT (*volatile copy)(Eterm,char*,ErlDrvSizeT)=erts_iolist_to_buf;
int main(void){return !atoms || !size || !copy;}
''')
    libraries = [archive, *(Path(p) for p in platform["native_tuple_bifs"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_iolist.o", "erts_iolist_size"),
            ("utils.o", "erl_grow_estack"),
            ("erl_bits.o", "erts_copy_bits_fwd"),
            ("atom.o", "init_atom_table"),
            ("erl_alloc.o", "erts_allctrs")):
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
            raise SystemExit("Missing iolist omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("iolist helpers consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("iolist helpers provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("iolist helpers consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    relative = "erts/emulator/beam/erl_iolist.c"
    provenance = {relative: dict(base_sha256=digest(original_source), sha256=digest(tree / relative),
        object_sha256=digest(objects / "erl_iolist.o"), staged=relative,
        shared_correction=True, nonnative_preserved=False)}
    header = "erts/emulator/beam/erl_iolist.h"
    base_header = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + header])
    provenance[header] = dict(base_sha256=hashlib.sha256(base_header).hexdigest(),
        sha256=digest(tree / header), staged=header, shared_correction=True, nonnative_preserved=False)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries},
        original_dependencies_sha256={str(p): digest(p) for p in [original_archive,*libraries[1:]]},
        original_source_sha256=digest(original_source), negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_iolist_linked=True, native_iolist_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, iolist_executed=False, memory_accounting_executed=False, signal_transit_accounting=False, opcode_trap_initialized=False, message_delivery=False, dictionary_gc=False, live_process_deletion=False, managed_trace_dispatch=False, trap_exports_initialized=False,
        include_directories=platform["native_tuple_bifs"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/otp-29.1.2-iolist.patch", ROOT / "ports/erts/tests/iolist.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
