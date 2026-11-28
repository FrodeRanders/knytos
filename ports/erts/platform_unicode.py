"""Qualify the pinned, unchanged common Unicode module without VM providers."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_unicode(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "unicode"
    work.mkdir()
    relative = "erts/emulator/beam/erl_unicode.c"
    source = tree / relative
    base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
    if source.read_bytes() != base:
        raise SystemExit("Common Unicode source changed from pin")
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    obj = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu/erl_unicode.o"
    strict = [*flags, "-c", source, "-o", work / "erl_unicode.o"]
    with (work / "strict.txt").open("w") as log:
        subprocess.run(strict, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT, check=True)
    archive = work / "libknytos_erts_unicode.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, obj], check=True)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
static int (*volatile simple)(const byte *, Uint, const byte **, Uint *, int *) = erts_analyze_utf8;
static int (*volatile extended)(const byte *, Uint, const byte **, Uint *, int *, Sint *, Uint) = erts_analyze_utf8_x;
static Eterm (*volatile list)(Eterm **, Uint, const byte *, Uint, Uint *, Uint *, Eterm) = erts_make_list_from_utf8_buf;
int main(void) { return !simple || !extended || !list; }
''')
    libraries = [archive, sdk / "libknytos_ethread.a"]
    commands = {"strict": [str(p) for p in strict]}
    controls = {}
    for label, selected in (("consumer", libraries), ("without-unicode", libraries[1:])):
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (label + ".elf")]
        commands[label] = [str(p) for p in command]
        with (work / (label + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if label == "consumer":
            if status: raise SystemExit("Common Unicode consumer did not link")
        else:
            missing = ["undefined symbol: " + symbol for symbol in
                       ("erts_analyze_utf8", "erts_analyze_utf8_x", "erts_make_list_from_utf8_buf")]
            if not status or any(d not in (work / (label + ".txt")).read_text() for d in missing):
                raise SystemExit("Common Unicode omission did not reject all consumers")
            controls[label] = dict(status=status, diagnostics=missing)
    (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
    spec = importlib.util.spec_from_file_location("unicode_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Unicode consumer retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
                  dependencies_sha256={str(p):digest(p) for p in libraries},
                  source_provenance={relative:dict(base_sha256=hashlib.sha256(base).hexdigest(),
                      sha256=digest(source), byte_identical=True, object_sha256=digest(obj))},
                  negative_controls=controls, sdk_weak_imports=imports,
                  consumer_elf_sha256=digest(work / "consumer.elf"),
                  full_allocator_executed=False, atom_table_initialized=False,
                  include_directories=list(dict.fromkeys(flags[i+1] for i,f in enumerate(flags) if f == "-I")),
                  inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (
                      Path(__file__).resolve(), ROOT / "ports/erts/tests/unicode.c",
                      ROOT / "ports/erts/otp-29.1.2-unicode.patch")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
