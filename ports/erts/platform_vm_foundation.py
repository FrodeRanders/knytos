"""Qualify the real shared pre-scheduler VM foundation and native identifiers."""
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


def qualify_vm_foundation(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "vm-foundation"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_vm_foundation.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in ("erl_global_literals", "erl_monitor_link", "erl_bif_unique", "erl_proc_sig_queue"))], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name in ("erl_init", "erl_global_literals", "erl_monitor_link", "erl_bif_unique", "erl_proc_sig_queue", "fixture"):
        source = ROOT / "ports/erts/tests/vm-foundation.c" if name == "fixture" else tree / ("erts/emulator/beam/"+name+".c")
        extra = ["-std=c11", "-Wextra"] if name == "fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native VM foundation strict compilation failed: "+name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erl_bif_unique.h"
static int (*volatile early)(int*,char**) = erts_knytos_early_init;
static void (*volatile foundation)(void) = erts_knytos_init_vm_foundation;
static void (*volatile ref)(Uint32*) = erts_make_ref_in_array;
static Sint64 (*volatile unique)(void) = erts_raw_get_unique_monotonic_integer;
int main(void) { return !early || !foundation || !ref || !unique; }
''')
    libraries = [archive, *(Path(p) for p in platform["native_time_core"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_global_literals.o", "init_global_literals"),
            ("erl_monitor_link.o", "erts_monitor_link_init"),
            ("erl_bif_unique.o", "erts_bif_unique_init"),
            ("erl_proc_sig_queue.o", "erts_proc_sig_queue_init"),
            ("erl_init.o", "erts_knytos_init_vm_foundation"),
            ("time.o", "erts_init_time"),
            ("hash.o", "hash_init")):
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
            raise SystemExit("Missing time-core omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("VM foundation consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("VM foundation provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("VM foundation consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative in ("erts/emulator/beam/erl_init.c", "erts/emulator/beam/erl_global_literals.c",
                     "erts/emulator/beam/erl_monitor_link.c", "erts/emulator/beam/erl_bif_unique.c",
                     "erts/emulator/beam/erl_proc_sig_queue.c"):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        normalized = []
        for data in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative VM foundation source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Native time patch changed nonnative source: " + relative)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), object_sha256=digest(objects / Path(relative).with_suffix(".o").name),
            nonnative_preserved=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_vm_foundation_linked=True, native_vm_foundation_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, caller_owned_raw_identifiers=True,
        include_directories=platform["native_time_core"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_vm_foundation.h",
            ROOT / "ports/erts/otp-29.1.2-vm-foundation.patch", ROOT / "ports/erts/tests/vm-foundation.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
