"""Qualify actual generated guard bindings and complete binary providers."""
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


def qualify_guard_dispatch(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "guard-dispatch"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    generated = tree / "erts/emulator/aarch64-unknown-knytos/opt/emu"
    names = ("erl_guard_bifs", "erl_bif_table", "erl_bif_binary", "erl_bif_guard")
    archive = work / "libknytos_erts_guard_dispatch.a"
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
        source = (ROOT / "ports/erts/tests/guard-dispatch.c" if name=="fixture" else
                  generated / (name+".c") if name in ("erl_guard_bifs", "erl_bif_table") else tree / ("erts/emulator/beam/"+name+".c"))
        extra = ["-std=c11", "-Wextra"] if name=="fixture" else []
        if run(name+"-strict", [*flags,*extra,"-c",source,"-o",work/(name+".o")]):
            raise SystemExit("Native guard dispatch strict compilation failed: "+name)
    regenerated = work / "regenerated"
    regenerated.mkdir()
    generator = tree / "erts/emulator/utils/make_tables"
    tables = [tree / "erts/emulator/beam" / n for n in ("atom.names", "erl_dirty_bif.tab", "bif.tab")]
    if run("regenerate", ["perl", generator, "-src", regenerated, "-include", regenerated,
                           "-dst", "no", "-jit", "no", *tables]):
        raise SystemExit("Could not regenerate guard catalog")
    generated_hashes = {}
    for name in ("erl_guard_bifs.c", "erl_bif_table.c", "erl_bif_table.h"):
        if (regenerated/name).read_bytes() != (generated/name).read_bytes():
            raise SystemExit("Generated guard catalog differs: "+name)
        generated_hashes[name] = digest(generated/name)
    rows = re.findall(r"^  \{(\w+), BIF_(\w+)\},$", (generated/"erl_guard_bifs.c").read_text(), re.M)
    entries = re.findall(r"^  \{(am_\w+), (am_\w+), (\d+), (\w+), (\w+), (BIF_KIND_\w+)\},$", (generated/"erl_bif_table.c").read_text(), re.M)
    indices = dict((n,int(i)) for n,i in re.findall(r"^#define BIF_(\w+) (\d+)$", (generated/"erl_bif_table.h").read_text(), re.M))
    source_guards = []
    for line in tables[-1].read_text().splitlines():
        if not line.startswith("ubif "): continue
        parts = line.split(); m = re.fullmatch(r"(.*):(.*)/(\d+)", parts[1])
        module,name,arity = m.groups(); symbol = parts[2] if len(parts)>2 else name.strip("'")+"_"+arity
        source_guards.append((symbol,int(arity)))
    if len(rows)!=73 or len(entries)!=553 or len(source_guards)!=73:
        raise SystemExit("Unexpected pinned guard/catalog cardinality")
    audit = []
    for (fn,index),(expected,arity) in zip(rows,source_guards):
        ix=indices[index]; entry=entries[ix]
        if fn!=expected or index!=fn or entry[4]!=fn or int(entry[2])!=arity or entry[5]!="BIF_KIND_GUARD":
            raise SystemExit("Guard source/catalog mapping mismatch: "+fn)
        audit.append(dict(function=fn,index=ix,arity=arity,module=entry[0],name=entry[1]))
    (work / "catalog-audit.json").write_text(json.dumps(dict(guards=audit,bif_entries=len(entries),
        generated_sha256=generated_hashes,generator_sha256=digest(generator),
        source_tables_sha256={str(p.relative_to(tree)):digest(p) for p in tables}),indent=2)+"\n")
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_bif_table.h"
static const ErtsUBif *volatile guards=erts_u_bifs;
static Export *volatile traps=bif_trap_exports__;
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
int main(void){return !guards || !traps || !init || !fini;}
''')
    libraries = [archive, *(Path(p) for p in platform["native_nfunc"]["dependencies_sha256"])]
    # Some common objects occur in several earlier qualification archives. Remove
    # the provider from every copy, so another archive cannot hide its omission.
    members = {p: subprocess.check_output([sdk / "llvm-ar", "t", p], text=True).splitlines()
               for p in libraries}
    cases = [("consumer", libraries, None)]
    for member, missing in (
            ("erl_guard_bifs.o", "erts_u_bifs"),
            ("erl_bif_table.o", "bif_trap_exports__"),
            ("erl_bif_binary.o", "erts_binary_part"),
            ("erl_bif_guard.o", "abs_1"),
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
            raise SystemExit("Missing guard_dispatch omission-control provider: " + member)
        cases.append(("without-" + member, selected, missing))
    controls = {}
    for name, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-Wl,--error-limit=0", "-o", work / (name + ".elf")]
        status = run(name, command)
        if missing is None:
            if status:
                raise SystemExit("guard_dispatch helpers consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("guard_dispatch helpers provider omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("early_init_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("guard_dispatch helpers consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    defined = subprocess.check_output([nm, "--defined-only", work / "consumer.elf"], text=True)
    if re.search(r"\bbif_table$",defined,re.M):
        raise SystemExit("Guard consumer unexpectedly retained full BIF registry")
    provenance = {}
    for relative in ("erts/emulator/beam/erl_bif_guard.c", "erts/emulator/beam/erl_bif_binary.c"):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        normalized = []
        for data in (base, (tree / relative).read_bytes()):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=data, capture_output=True)
            if result.returncode not in (0,1):
                raise SystemExit("Could not qualify nonnative guard source")
            normalized.append(re.sub(rb"\s+",b"",result.stdout))
        if normalized[0]!=normalized[1]:
            raise SystemExit("Guard extension changed nonnative source: "+relative)
        provenance[relative]=dict(base_sha256=hashlib.sha256(base).hexdigest(),sha256=digest(tree/relative),
            object_sha256=digest(objects/Path(relative).with_suffix(".o").name),staged=relative,nonnative_preserved=True)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries},
        negative_controls=controls, generated_sha256=generated_hashes,
        generated_objects_sha256={name:digest(objects/(name+".o")) for name in ("erl_guard_bifs","erl_bif_table")},
        guards=len(rows), bif_entries=len(entries),
        full_bif_registry_retained=False, trap_exports_initialized=False,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
        native_guard_dispatch_linked=True, native_guard_dispatch_executed=False,
        managed_participants=False, full_vm_boot=False, process_signal_delivery=False,
        monitor_operations=False, live_processes=False, scheduler_threads_started=False,
        scheduler_tsd_installed=False, active_queues=False, port_dispatch=False, binary_slice_executed=False, length_trap_dispatch=False, signal_transit_accounting=False, opcode_trap_initialized=False, message_delivery=False, dictionary_gc=False, live_process_deletion=False, managed_trace_dispatch=False,
        include_directories=platform["native_nfunc"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/otp-29.1.2-guard-dispatch.patch", ROOT / "ports/erts/tests/guard-dispatch.c")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
