"""Qualify the complete native term and static-map providers without activation."""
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


def qualify_term_core(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "term-core"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_term_core.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in ("erl_term_hashing","erl_map","erl_arith","io","erl_node_tables"))], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name in ("erl_term_hashing", "erl_map", "erl_arith", "io", "erl_node_tables", "fixture"):
        source = (ROOT / "ports/erts/tests/term-core.c" if name=="fixture" else tree / ("erts/emulator/beam/"+name+".c"))
        extra = ["-std=c11", "-Wextra"] if name=="fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native Term core strict compilation failed: "+name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_term_hashing.h"
#include "erl_map.h"
#include "erl_bits.h"
#include "big.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static Uint32 (*volatile portable)(Eterm)=make_hash2;
static UWord (*volatile internal)(Eterm)=erts_internal_hash;
static Eterm (*volatile maps)(ErtsHeapFactory*,Eterm*,Eterm*,Uint)=erts_map_from_ks_and_vs;
static Eterm (*volatile bits)(ErtsHeapFactory*,Uint,Uint,byte**)=erts_hfact_new_bitstring;
static void (*volatile factory)(ErtsHeapFactory*,Eterm*,Uint,ErlOffHeap*)=erts_factory_static_init;
static Eterm (*volatile big)(Uint64,Eterm**)=erts_uint64_to_big;
static void (*volatile block)(ErtsBlockHashState*,const byte*,Uint,Uint32)=erts_block_hash_init;
static int (*volatile iov)(Uint32*,Uint*,ErtsIovBlockHashState*)=erts_iov_block_hash;
int main(void){return !atoms || !portable || !internal || !maps || !bits || !factory || !big || !block || !iov;}
''')
    libraries = [archive, *(Path(p) for p in platform["native_bif_core"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_term_hashing.o", "make_hash2"),
            ("erl_map.o", "erts_map_from_ks_and_vs"),
            ("erl_arith.o", "erts_get_positive_zero_float"),
            ("io.o", "erts_port"),
            ("erl_node_tables.o", "erts_this_node"),
            ("erl_bits.o", "erts_hfact_new_bitstring"),
            ("erl_message.o", "erts_factory_static_init"),
            ("utils.o", "erl_grow_estack"),
            ("big.o", "erts_uint64_to_big"),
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
            raise SystemExit("Missing term-core omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("Term core consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Term core provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Term core consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for name in ("erl_term_hashing", "erl_map", "erl_arith", "io", "erl_node_tables"):
        relative="erts/emulator/beam/"+name+".c"
        base=subprocess.check_output(["git","-C",otp_source,"show",pin+":"+relative])
        expected=base
        if name=="erl_term_hashing":
            assert base.count(b"no_final_bytes = (Uint) bsz;")==1
            expected=base.replace(b"no_final_bytes = (Uint) bsz;",b"no_final_bytes = (Uint) bix;")
        if (tree/relative).read_bytes()!=expected:
            raise SystemExit("Term provider changed beyond its declared IOV correction: "+relative)
        provenance[relative]=dict(base_sha256=hashlib.sha256(base).hexdigest(),sha256=digest(tree/relative),
            object_sha256=digest(objects/(name+".o")),matches_pin=name!="erl_term_hashing",shared_iov_tail_fix=name=="erl_term_hashing")
    # The complete original module is a discriminating native regression
    # provider, never the default archive or a substituted hash implementation.
    original=work/"uncorrected.c"
    original.write_bytes(subprocess.check_output(["git","-C",otp_source,"show",pin+":erts/emulator/beam/erl_term_hashing.c"]))
    if run("uncorrected-strict",[*flags,"-ffunction-sections","-fdata-sections","-c",original,"-o",work/"uncorrected.o"]):
        raise SystemExit("Original IOV provider failed strict compilation")
    uncorrected=work/"libknytos_erts_term_uncorrected.a"
    subprocess.run([sdk/"llvm-ar","rcs",uncorrected,work/"uncorrected.o",*(objects/(n+".o") for n in ("erl_map","erl_arith","io","erl_node_tables"))],check=True)
    import sys
    subprocess.run([sys.executable,ROOT/"ports/erts/check-term-reference.py","--output",work/"reference"],check=True)
    subprocess.run([sys.executable,ROOT/"ports/erts/tests/check-iov-tail.py","--otp-source",otp_source,"--output",work/"iov-tail-host"],check=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_term_core_linked=True, native_term_core_executed=False,
        uncorrected_dependencies_sha256={str(uncorrected):digest(uncorrected),**{str(p):digest(p) for p in libraries[1:]}},
        uncorrected_source_sha256=digest(original),
        reference=json.loads((work/"reference/result.json").read_text()),iov_tail_host=json.loads((work/"iov-tail-host/result.json").read_text()),
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, term_operations_executed=False,port_table_initialized=False,node_tables_initialized=False,
        include_directories=platform["native_bif_core"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/check-term-reference.py", ROOT / "ports/erts/tests/check-iov-tail.py",
            ROOT / "ports/erts/tests/term-core-reference.escript", ROOT / "ports/erts/tests/term-core-vectors.h", ROOT / "ports/erts/tests/term-core-vectors.json",
            ROOT / "ports/erts/otp-29.1.2-term-core.patch", ROOT / "ports/erts/tests/term-core.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
