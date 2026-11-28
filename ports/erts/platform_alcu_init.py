"""Qualify real common allocator utility initialization and fatal thread routing."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
TARGET = "aarch64-unknown-knytos"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_alcu_init(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "alcu-init"
    work.mkdir()
    objects = tree / f"erts/emulator/obj/{TARGET}/opt/emu"
    archive = work / "libknytos_erts_alcu_init.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, objects / "erl_alloc_util.o", objects / "erl_init.o"], check=True)
    partial = work / "alcu-only.a"
    subprocess.run([sdk / "llvm-ar", "rcs", partial, objects / "erl_alloc_util.o"], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    consumer = work / "consumer.c"
    consumer.write_text('#include "config.h"\n#include "sys.h"\n#include "global.h"\n#include "erl_alloc.h"\n'
        'static void (*volatile init)(AlcUInit_t *) = erts_alcu_init;\n'
        'static void (*volatile fatal)(int,const char *) = erts_thr_fatal_error;\n'
        'int main(void) { return !init || !fatal; }\n')
    thread = sdk / "libknytos_ethread.a"
    libraries = [archive, thread]
    controls = {}
    for label, selected, missing in (("consumer", libraries, None),
            ("common", [thread], "erts_alcu_init"),
            ("fatal", [partial, thread], "erts_thr_fatal_error"),
            ("ethread", [archive], "ethr_mutex_init")):
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (label + ".elf")]
        with (work / (label + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if missing is None:
            if status: raise SystemExit("Real common allocator utility link failed")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (label + ".txt")).read_text():
                raise SystemExit("Allocator utility omission failed: " + label)
            controls[label] = dict(status=status, diagnostic=diagnostic)
    checker_spec = importlib.util.spec_from_file_location("alcu_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(checker_spec)
    checker_spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Allocator bootstrap retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for name in ("erl_alloc_util.c", "erl_init.c"):
        relative = "erts/emulator/beam/" + name
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        normalized = []
        for source in (base, (tree / relative).read_bytes()):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=source, stdout=subprocess.PIPE)
            if result.returncode not in (0, 1): raise SystemExit("Cannot verify common bootstrap source")
            normalized.append(b"\n".join(line.strip() for line in result.stdout.splitlines() if line.strip()))
        if normalized[0] != normalized[1]: raise SystemExit("Native bootstrap changed nonnative source: " + name)
        # Repeat the strict metadata preflight for the utility object too.
        with (work / (name + "-strict.txt")).open("w") as log:
            subprocess.run([*flags, "-c", tree / relative, "-o", work / (name + ".o")], cwd=out / "build",
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(), sha256=digest(tree / relative),
                                   nonnative_preserved=True, object_sha256=digest(objects / Path(name).with_suffix(".o")))
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
                  dependencies_sha256={str(p):digest(p) for p in libraries},
                  source_provenance=provenance, negative_controls=controls, sdk_weak_imports=imports,
                  consumer_elf_sha256=digest(work / "consumer.elf"), full_allocator_executed=False,
                  include_directories=list(dict.fromkeys(flags[i+1] for i,f in enumerate(flags) if f == "-I")),
                  inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (
                      Path(__file__).resolve(), ROOT / "ports/erts/tests/alcu-init.c",
                      ROOT / "ports/erts/otp-29.1.2-alcu-init.patch")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
