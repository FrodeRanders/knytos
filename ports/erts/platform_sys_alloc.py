"""Qualify native system allocation and the genuine common allocator build."""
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


def qualify_sys_alloc(out, tree, sdk, toolchain, platform, otp_source, pin, native_alloc_fatal=False):
    work = out / "sys-alloc"
    work.mkdir()
    objects = tree / f"erts/emulator/obj/{TARGET}/opt/emu"
    archive = work / "libknytos_erts_sys_alloc.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, objects / "erts_sys_alloc.o"], check=True)
    common_command = platform["common_preflight"]["erl_init.c"]["command"]
    flags = common_command[:common_command.index("-c")]
    consumer = work / "consumer.c"
    consumer.write_text('#include "config.h"\n#include "sys.h"\n#include "global.h"\n#include "erl_alloc.h"\n'
        '_Static_assert(ERTS_HAVE_ERTS_SYS_ALIGNED_ALLOC == 1, "Native aligned allocation not selected");\n'
        '_Static_assert(!HAVE_ERTS_MSEG, "Native allocation unexpectedly selected mseg");\n'
        'static void (*volatile init)(void) = erts_sys_alloc_init;\n'
        'static void *(*volatile alloc)(ErtsAlcType_t,void*,Uint) = erts_sys_alloc;\n'
        'static void *(*volatile resize)(ErtsAlcType_t,void*,void*,Uint) = erts_sys_realloc;\n'
        'static void (*volatile release)(ErtsAlcType_t,void*,void*) = erts_sys_free;\n'
        'static void *(*volatile aligned)(UWord,UWord) = erts_sys_aligned_alloc;\n'
        'static void *(*volatile aligned_resize)(UWord,void*,UWord,UWord) = erts_sys_aligned_realloc;\n'
        'static void (*volatile aligned_release)(UWord,void*) = erts_sys_aligned_free;\n'
        'int main(void) { return !init || !alloc || !resize || !release || !aligned || !aligned_resize || !aligned_release; }\n')
    controls = {}
    for name, libraries in (("consumer", [archive]), ("reject-archive", [])):
        command = [*flags, consumer, *libraries, *shlex.split(toolchain["LDFLAGS"]),
                   *shlex.split(toolchain["LIBS"]), "-o", work / (name + ".elf")]
        with (work / (name + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if name == "consumer" and status:
            raise SystemExit("Native system allocator did not link")
        if name != "consumer":
            if not status or "undefined symbol: erts_sys_alloc" not in (work / (name + ".txt")).read_text():
                raise SystemExit("Native system allocator omission did not reject")
            controls[name] = dict(status=status, diagnostic="undefined symbol: erts_sys_alloc")
    spec = importlib.util.spec_from_file_location("sys_alloc_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    source = tree / "erts/emulator/sys/knytos/erts_sys_alloc.c"
    for name, extra, diagnostic in (
        ("backend", ["-UERTS_KNYTOS_SYS_ALLOC"], "requires the selected worker-libc backend"),
        ("mseg", ["-DERTS_HAVE_GENUINE_OS_MMAP=1"], "has no memory-segment backend"),
    ):
        with (work / ("reject-" + name + ".txt")).open("w") as log:
            status = subprocess.run([*flags, *extra, "-fsyntax-only", source], cwd=out / "build",
                                    stdout=log, stderr=subprocess.STDOUT).returncode
        if not status or diagnostic not in (work / ("reject-" + name + ".txt")).read_text():
            raise SystemExit("Native allocator profile rejection failed: " + name)
        controls[name] = dict(status=status, diagnostic=diagnostic)
    provenance = {}
    for relative in ("erts/emulator/beam/erl_alloc.c", "erts/emulator/beam/erl_alloc_util.c"):
        original = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        patched = (tree / relative).read_bytes()
        if relative.endswith("erl_alloc.c") and not native_alloc_fatal:
            if original != patched:
                raise SystemExit("Common allocator source differs from pin")
        else:
            normalized = []
            for text in (original, patched):
                control = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=text, stdout=subprocess.PIPE)
                if control.returncode not in (0, 1):
                    raise SystemExit("Cannot verify native allocator utility patch")
                normalized.append(b"\n".join(line.strip() for line in control.stdout.splitlines() if line.strip()))
            if normalized[0] != normalized[1]:
                raise SystemExit("Native utility patch changed nonnative source")
        provenance[relative] = dict(base_sha256=hashlib.sha256(original).hexdigest(),
                                   sha256=digest(tree / relative), nonnative_preserved=True,
                                   byte_identical=original == patched,
                                   object_sha256=digest(objects / (Path(relative).stem + ".o")))
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Native allocator consumer retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
                  consumer_elf_sha256=digest(work / "consumer.elf"), source_provenance=provenance,
                  negative_controls=controls, full_allocator_executed=False, sdk_weak_imports=imports,
                  include_directories=list(dict.fromkeys(flags[i+1] for i,f in enumerate(flags) if f == "-I")),
                  inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (
                      ROOT / "ports/erts/erts_sys_alloc.c", ROOT / "ports/erts/tests/sys-alloc.c",
                      Path(__file__).resolve(), ROOT / "ports/erts/otp-29.1.2-sys-alloc.patch")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
