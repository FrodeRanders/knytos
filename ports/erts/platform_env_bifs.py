"""Qualify actual environment BIFs and complete conversion providers."""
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


def qualify_env_bifs(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "env-bifs"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    names = ("erl_bif_os", "erl_osenv", "binary")
    archive = work / "libknytos_erts_env_bifs.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in names)], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    for name in (*names, "fixture"):
        source = (ROOT / "ports/erts/tests/env-bifs.c" if name=="fixture" else
                  tree / "erts/emulator/sys/common/erl_osenv.c" if name=="erl_osenv" else tree / ("erts/emulator/beam/"+name+".c"))
        extra = ["-std=c11", "-Wextra"] if name=="fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native environment BIF strict compilation failed: "+name)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "bif.h"
static BifFunction volatile roots[]={os_env_0,os_getenv_1,os_putenv_2,os_unsetenv_1,os_timestamp_0,os_getpid_0,os_set_signal_2};
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
int main(void){return !roots[0] || !init || !fini;}
''')
    libraries = [archive, *(Path(p) for p in platform["native_guard_dispatch"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_bif_os.o", "os_getenv_1"),
            ("erl_osenv.o", "erts_osenv_get_term"),
            ("binary.o", "erts_bin_bytes_to_list"),
            ("erl_unicode.o", "erts_native_filename_need"),
            ("erts_sys_env.o", "erts_sys_rlock_global_osenv"),
            ("erl_process.o", "erts_init_empty_process"),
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
            raise SystemExit("Missing env_bifs omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("env_bifs helpers consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("env_bifs helpers provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("env_bifs_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("env_bifs helpers consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative in ("erts/emulator/beam/erl_bif_os.c", "erts/emulator/sys/common/erl_osenv.c", "erts/emulator/beam/binary.c"):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        normalized = []
        for data in (base, (tree / relative).read_bytes()):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0,1):
                raise SystemExit("Could not qualify nonnative environment source")
            normalized.append(re.sub(rb"\s+",b"",result.stdout))
        if normalized[0]!=normalized[1]:
            raise SystemExit("Environment extension changed nonnative source: "+relative)
        provenance[relative]=dict(base_sha256=hashlib.sha256(base).hexdigest(),sha256=digest(tree/relative),
            object_sha256=digest(objects/Path(relative).with_suffix(".o").name),staged=relative,nonnative_preserved=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries},
        negative_controls=controls, environment_term_conversion_linked=True,
        unix_signals=False, unix_process_identity=False,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_env_bifs_linked=True, native_env_bifs_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, environment_terms_executed=False, signal_transit_accounting=False, opcode_trap_initialized=False, message_delivery=False, dictionary_gc=False, live_process_deletion=False, managed_trace_dispatch=False,
        include_directories=platform["native_guard_dispatch"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/otp-29.1.2-env-bifs.patch", ROOT / "ports/erts/tests/env-bifs.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
