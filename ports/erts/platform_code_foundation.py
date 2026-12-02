"""Qualify the complete native code-foundation core constructor without activation."""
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


def qualify_code_foundation(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "code-foundation"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_code_foundation.a"
    members = ["erl_debugger","code_ix","erl_fun","index","beam_emu"]
    if (tree / "erts/emulator/sys/knytos/erts_atom_core.h").is_file():
        # The common index observer uses the actual atom phase provider even
        # before atom construction. Its data/functions remain uninitialized.
        members.append("atom")
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in members)], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name in ("erl_init", "erl_debugger", "code_ix", "erl_fun", "index", "beam_emu", "fixture"):
        source = ROOT / "ports/erts/tests/code-foundation.c" if name == "fixture" else tree / ("erts/emulator/beam/"+("emu/" if name=="beam_emu" else "")+name+".c")
        extra = ["-std=c11", "-Wextra"] if name == "fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native Code foundation strict compilation failed: "+name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_code_foundation.h"
static int (*volatile early)(int*,char**) = erts_knytos_early_init;
static void (*volatile foundation)(void) = erts_knytos_init_vm_foundation;
static void (*volatile process)(int,int,int) = erts_knytos_init_process_core;
static void (*volatile post)(void) = erts_knytos_init_code_foundation;
static int (*volatile snapshot)(struct erts_knytos_code_snapshot*) = erts_knytos_code_foundation_snapshot;
int main(void) { return !early || !foundation || !process || !post || !snapshot; }
''')
    libraries = [archive, *(Path(p) for p in platform["native_post_scheduler"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_init.o", "erts_knytos_init_code_foundation"),
            ("erl_debugger.o", "erts_init_debugger"),
            ("code_ix.o", "erts_code_ix_init"),
            ("erl_fun.o", "erts_init_fun_table"),
            ("index.o", "erts_index_init"),
            ("beam_emu.o", "beam_unloaded_fun"),
            ("hash.o", "hash_init"),
            ("ethr_rwmutex.o", "ethr_rwmutex_init_opt"),
            ("ethr_mutex.o", "ethr_mutex_init")):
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
            raise SystemExit("Missing code-foundation omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("Code foundation consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Code foundation provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Code foundation consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative in ("erts/emulator/beam/erl_init.c", "erts/emulator/beam/erl_debugger.c",
                     "erts/emulator/beam/code_ix.c", "erts/emulator/beam/erl_fun.c",
                     "erts/emulator/beam/index.c", "erts/emulator/beam/emu/beam_emu.c"):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        normalized = []
        for data in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative Code foundation source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Native scheduler patch changed nonnative source: " + relative)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), object_sha256=digest(objects / Path(relative).with_suffix(".o").name),
            nonnative_preserved=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_code_foundation_linked=True, native_code_foundation_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, atom_table_initialized=False,
        include_directories=platform["native_post_scheduler"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_code_foundation.h",
            ROOT / "ports/erts/otp-29.1.2-code-foundation.patch", ROOT / "ports/erts/tests/code-foundation.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
