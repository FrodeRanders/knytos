"""Qualify the complete native BIF metadata constructor without activation."""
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


def qualify_bif_core(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "bif-core"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_bif_core.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in ("erl_bif_info","erl_bif_ddll","erts_os_info","erts_sys_ddll"))], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name in ("export", "erl_bif_info", "erl_bif_ddll", "erl_init", "erts_os_info", "erts_sys_ddll", "fixture"):
        source = (ROOT / "ports/erts/tests/bif-core.c" if name=="fixture" else
                  tree / ("erts/emulator/sys/knytos/"+name+".c" if name.startswith("erts_") else "erts/emulator/beam/"+name+".c"))
        extra = ["-std=c11", "-Wextra"] if name=="fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native BIF core strict compilation failed: "+name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_bif_core.h"
#include "erts_table_core.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static void (*volatile tables)(void)=erts_knytos_init_table_core;
static void (*volatile init)(void)=erts_knytos_init_bif_core;
static void (*volatile flavor)(char*,unsigned)=os_flavor;
static const void *(*volatile trap)(unsigned)=erts_knytos_bif_trap;
static int (*volatile openlib)(const char*,void**,ErtsSysDdllError*)=erts_sys_ddll_open;
static int (*volatile sym)(void*,const char*,void**,ErtsSysDdllError*)=erts_sys_ddll_sym2;
static int (*volatile close_lib)(void*,ErtsSysDdllError*)=erts_sys_ddll_close2;
int main(void){return !atoms || !tables || !init || !flavor || !trap || !openlib || !sym || !close_lib;}
''')
    libraries = [archive, *(Path(p) for p in platform["native_table_core"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_bif_info.o", "erts_bif_info_init"),
            ("erl_bif_ddll.o", "erts_ddll_init"),
            ("erts_os_info.o", "os_type"),
            ("erts_sys_ddll.o", "erl_sys_ddll_init"),
            ("export.o", "erts_export_put"),
            ("erl_global_literals.o", "erts_global_literal_allocate"),
            ("index.o", "erts_index_init"),
            ("hash.o", "hash_init"),
            ("ethr_rwmutex.o", "ethr_rwmutex_init_opt"),
            ("atom.o", "init_atom_table"),
            ("erl_init.o", "erts_knytos_init_bif_core")):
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
            raise SystemExit("Missing bif-core omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("BIF core consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("BIF core provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("BIF core consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative, staged in (
            ("erts/emulator/beam/export.c", "erts/emulator/beam/export.c"),
            ("erts/emulator/beam/erl_bif_info.c", "erts/emulator/beam/erl_bif_info.c"),
            ("erts/emulator/beam/erl_bif_ddll.c", "erts/emulator/beam/erl_bif_ddll.c"),
            ("erts/emulator/beam/erl_init.c", "erts/emulator/beam/erl_init.c"),
            ("erts/emulator/sys/unix/erl_unix_sys_ddll.c", "erts/emulator/sys/knytos/erts_sys_ddll.c")):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / staged).read_bytes()
        normalized = []
        for data in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative BIF core source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Native BIF patch changed nonnative source: " + relative)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / staged), object_sha256=digest(objects / Path(staged).with_suffix(".o").name), staged=staged,
            nonnative_preserved=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_bif_core_linked=True, native_bif_core_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, bif_metadata_initialized=False, runtime_kernel_release=False, dynamic_loading=False,
        include_directories=platform["native_table_core"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_bif_core.h", ROOT / "ports/erts/erts_os_info.c",
            ROOT / "ports/erts/otp-29.1.2-bif-core.patch", ROOT / "ports/erts/tests/bif-core.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
