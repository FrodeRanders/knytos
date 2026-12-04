"""Qualify actual math BIFs and native finite-result error policy."""
import hashlib
import importlib.util
import math
import platform as host_platform
import struct
import sys
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_math_bifs(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "math-bifs"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    names = ("erl_math",)
    archive = work / "libknytos_erts_math_bifs.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *(objects / (name+".o") for name in names)], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}

    def run(label, command):
        commands[label] = [str(p) for p in command]
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (label + ".txt")).open("w") as log:
            return subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode

    original_source = work / "original.c"
    original_source.write_bytes(subprocess.check_output(["git", "-C", otp_source, "show", pin + ":erts/emulator/beam/erl_math.c"]))
    for name in ("erl_math", "original", "fixture", "control"):
        source = (ROOT / "ports/erts/tests/math-bifs.c" if name in ("fixture","control") else
                  original_source if name=="original" else tree / "erts/emulator/beam/erl_math.c")
        extra = (["-std=c11", "-Wextra", *(["-DCASE=550"] if name=="control" else [])] if name in ("fixture","control") else
                 ["-Dmath_asin_1=erts_original_math_asin_1"] if name=="original" else [])
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native math BIF strict compilation failed: "+name)
    original_archive = work / "libknytos_erts_math_bifs_original.a"
    subprocess.run([sdk / "llvm-ar", "rcs", original_archive, work / "original.o"], check=True)
    fixture_text=(ROOT / "ports/erts/tests/math-bifs.c").read_text()
    rows=re.findall(r"^    \{(math_\w+),([^,]+),([^,]+),([^}]+)\},$",fixture_text,re.M)
    functions=re.findall(r"^BIF_RETTYPE (math_\w+)\(",original_source.read_text(),re.M)
    if len(rows)!=24 or {row[0] for row in rows}!=set(functions):
        raise SystemExit("Math oracle/provider coverage differs")
    def ordered(value):
        bits=int.from_bytes(struct.pack(">d",value),"big")
        return (~bits)&((1<<64)-1) if bits>>63 else bits|(1<<63)
    oracles=[]
    for function,x,y,expected in rows:
        name,arity=function[5:].rsplit("_",1);args=[float.fromhex(x),float.fromhex(y)][:int(arity)]
        actual=float(getattr(math,name)(*args));distance=abs(ordered(actual)-ordered(float.fromhex(expected)))
        if distance>8:raise SystemExit("Host math oracle disagrees: "+function)
        oracles.append(dict(function=function,arguments=[a.hex() for a in args],expected=expected,
                            host_result=actual.hex(),host_ulps=distance,maximum_ulps=8))
    (work / "oracle-vectors.json").write_text(json.dumps(dict(python=sys.version,platform=host_platform.platform(),vectors=oracles),indent=2)+"\n")
    consumer = work / "consumer.c"
    consumer.write_text('#include "config.h"\n#include "sys.h"\n#include "global.h"\n#include "bif.h"\n'
        '#if defined(NO_ACOSH) || defined(NO_ASINH) || defined(NO_ATANH) || defined(NO_ERF) || defined(NO_ERFC)\n'
        '#error "Native math qualification requires every optional provider"\n#endif\n'
        'static BifFunction volatile roots[]={'+','.join(functions)+'};\n'
        'static void (*volatile init)(Process*)=erts_init_empty_process;\n'
        'static void (*volatile fini)(Process*)=erts_cleanup_empty_process;\n'
        'int main(void){return !roots[0] || !init || !fini;}\n')
    libraries = [archive, *(Path(p) for p in platform["native_env_bifs"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_math.o", "math_cos_1"),
            ("big.o", "big_to_double"),
            ("utils.o", "erts_heap_alloc"),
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
            raise SystemExit("Missing math_bifs omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    sdk_partials = {};sdk_backends = {}
    for name in ("libc.a", "libknytos_cabi.a"):
        path=sdk/name
        defined=subprocess.run([nm,"-A","--defined-only",path],capture_output=True,text=True,check=True).stdout
        lines=[line for line in defined.splitlines() if re.search(r"\b[TW] acos$",line)]
        members=sorted({line[len(str(path))+1:].split(":",1)[0] for line in lines})
        if not members:raise SystemExit("Missing SDK acos provider: "+name)
        partial=work/("without-acos-"+name);shutil.copyfile(path,partial)
        subprocess.run([sdk/"llvm-ar","d",partial,*members],check=True)
        remaining=subprocess.run([nm,"-A","--defined-only",partial],capture_output=True,text=True,check=True).stdout
        if re.search(r"\b[TW] acos$",remaining,re.M):raise SystemExit("SDK acos omission incomplete")
        sdk_partials[str(path)]=partial
        sdk_backends[name]=dict(sha256=digest(path),omitted_members=members,definitions=lines)
    cases.append(("without-sdk-acos",libraries,"acos"))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        if name=="without-sdk-acos":
            command=[sdk_partials.get(str(arg),arg) for arg in command]
        if name=="consumer":command.append("-Wl,-Map="+str(work/"consumer.map"))
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("math_bifs helpers consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("math_bifs helpers provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("math_bifs_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("math_bifs helpers consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    (work / "backend-link-map.txt").write_text("\n".join(line for line in (work/"consumer.map").read_text().splitlines()
        if any(".text."+function[5:].rsplit("_",1)[0] in line for function in functions))+"\n")
    provenance = {}
    for relative in ("erts/emulator/beam/erl_math.c",):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        normalized = []
        for data in (base, (tree / relative).read_bytes()):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0,1):
                raise SystemExit("Could not qualify nonnative math source")
            normalized.append(re.sub(rb"\s+",b"",result.stdout))
        if normalized[0]!=normalized[1]:
            raise SystemExit("Math extension changed nonnative source: "+relative)
        provenance[relative]=dict(base_sha256=hashlib.sha256(base).hexdigest(),sha256=digest(tree/relative),
            object_sha256=digest(objects/Path(relative).with_suffix(".o").name),staged=relative,nonnative_preserved=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries},
        negative_controls=controls, math_functions=len(rows), oracle_vectors=oracles,
        original_archive_path=str(original_archive),original_archive_sha256=digest(original_archive),
        original_dependencies_sha256={str(p):digest(p) for p in [original_archive,*libraries[1:]]},
        original_entrypoint_renames=1,
        sdk_math_backends=sdk_backends,
        native_finite_erange_accepted=True,native_finite_edom_rejected=True,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_math_bifs_linked=True, native_math_bifs_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, math_bifs_executed=False, signal_transit_accounting=False, opcode_trap_initialized=False, message_delivery=False, dictionary_gc=False, live_process_deletion=False, managed_trace_dispatch=False,
        include_directories=platform["native_env_bifs"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/otp-29.1.2-math-bifs.patch", ROOT / "ports/erts/tests/math-bifs.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
