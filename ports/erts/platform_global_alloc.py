"""Qualify the actual common early allocator prefix and native profile owner."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_global_alloc(out, tree, sdk, toolchain, platform, otp_source, pin, native_errno=False, native_safe_hash=False, native_pollset=False):
    from platform_afit_start import NAMES
    work = out / "global-alloc"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_alloc_bootstrap.a"
    errno_objects = [objects / "erl_errno_str.o"] if native_errno else []
    hash_objects = [objects / "safe_hash.o"] if native_safe_hash else []
    subprocess.run([sdk / "llvm-ar", "rcs", archive, objects / "erl_async.o",
                    objects / "erts_alloc_bootstrap.o", *errno_objects, *hash_objects], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}
    sources = [
            ("async", tree / "erts/emulator/beam/erl_async.c", []),
            ("native", tree / "erts/emulator/sys/knytos/erts_alloc_bootstrap.c", ["-std=c11", "-Wextra"]),
            ("fixture", ROOT / "ports/erts/tests/global-alloc.c", ["-std=c11", "-Wextra"])]
    if native_errno:
        sources.extend((("errno", tree / "erts/emulator/beam/erl_errno_str.c", []),
                        ("signed-format", tree / "erts/lib_src/common/erl_printf_format.c", []),
                        ("errno-fixture", ROOT / "ports/erts/tests/errno.c", ["-std=c11", "-Wextra"])))
    if native_safe_hash:
        sources.extend((("safe-hash", tree / "erts/emulator/beam/safe_hash.c", []),
                        ("safe-hash-fixture", ROOT / "ports/erts/tests/safe-hash.c", ["-std=c11", "-Wextra"])))
    if native_pollset:
        sources.append(("pollset-fixture", ROOT / "ports/erts/tests/pollset.c", ["-std=c11", "-Wextra"]))
    for label, source, extra in sources:
        command = [*flags, *extra, "-c", source, "-o", work / (label + ".o")]
        commands[label + "-strict"] = [str(p) for p in command]
        with (work / (label + "-strict.txt")).open("w") as log:
            subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT, check=True)
    relative = "erts/emulator/beam/erl_async.c"
    base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
    if base != (tree / relative).read_bytes():
        raise SystemExit("Async configuration provider changed from the pin")
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_alloc.h"
#include "erl_driver.h"
#include "erl_sched_spec_pre_alloc.h"
#include "erts_alloc_bootstrap.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static int (*volatile prefix)(int*,char**) = erts_knytos_early_allocator_prefix;
static void (*volatile initialize)(int*,char**,ErtsAllocInitOpts*) = erts_alloc_init;
static erts_sspa_data_t *(*volatile preallocate)(size_t,int,int,const char*) = erts_sspa_create;
int main(void) { return !bootstrap || !prefix || !initialize || !preallocate; }
''')
    if native_errno:
        consumer.write_text(consumer.read_text().replace('int main(void)',
            'static void (*volatile cache)(void) = erts_errno_init;\n'
            'static void (*volatile lock)(void) = erts_errno_late_init;\n'
            'static char *(*volatile lookup)(int) = erl_errno_id;\nint main(void)').replace(
                'return !bootstrap', 'return !cache || !lock || !lookup || !bootstrap'))
    if native_safe_hash:
        consumer.write_text(consumer.read_text().replace('#include "erl_driver.h"',
            '#include "erl_driver.h"\n#include "safe_hash.h"').replace('int main(void)',
            'static void *(*volatile find)(SafeHash*,void*) = safe_hash_get;\n'
            'static SafeHash *(*volatile registry)(ErtsAlcType_t,SafeHash*,char*,erts_lock_flags_t,int,SafeHashFunctions) = safe_hash_init;\nint main(void)').replace(
                'return !cache', 'return !find || !registry || !cache'))
    if native_pollset:
        consumer.write_text(consumer.read_text().replace('#include "erl_driver.h"',
            '#include "erl_driver.h"\n#include "knytos.h"').replace('int main(void)',
            'static int32_t (*volatile poll_create)(struct knytos_pollset**) = knytos_pollset_create;\n'
            'static int32_t (*volatile poll_timer)(struct knytos_pollset*,uint64_t,uint64_t*) = knytos_pollset_timer;\n'
            'static int32_t (*volatile poll_wait)(struct knytos_pollset*,int64_t,struct knytos_poll_result*) = knytos_pollset_wait;\n'
            'static int32_t (*volatile poll_cancel)(struct knytos_pollset*,uint64_t) = knytos_pollset_cancel;\n'
            'static int32_t (*volatile poll_interrupt)(const struct knytos_pollset*,uint32_t) = knytos_pollset_interrupt;\n'
            'static int32_t (*volatile poll_destroy)(struct knytos_pollset*) = knytos_pollset_destroy;\nint main(void)').replace(
                'return !find', 'return !poll_create || !poll_timer || !poll_wait || !poll_cancel || !poll_interrupt || !poll_destroy || !find'))
    pre_init = out / "pre-init/libknytos_erts_pre_init.a"
    cpu = Path(platform["native_internal"]["cpu_archive"])
    libraries = [archive, *(Path(p) for p in platform["native_terminal_exit"]["dependencies_sha256"]), pre_init, cpu]
    cases = [("consumer", libraries, None)]
    for name, member, symbol in (("native", "erl_async", "erts_knytos_bootstrap_allocators"),
                                  ("async", "erts_alloc_bootstrap", "erts_async_max_threads")):
        partial = work / ("without-" + name + ".a")
        subprocess.run([sdk / "llvm-ar", "rcs", partial, objects / (member + ".o"), *errno_objects, *hash_objects], check=True)
        cases.append((name, [partial, *libraries[1:]], symbol))
    if native_errno:
        partial = work / "without-errno.a"
        subprocess.run([sdk / "llvm-ar", "rcs", partial, objects / "erl_async.o",
                        objects / "erts_alloc_bootstrap.o", *hash_objects], check=True)
        cases.append(("errno", [partial, *libraries[1:]], "erts_errno_init"))
    if native_safe_hash:
        partial = work / "without-safe-hash.a"
        subprocess.run([sdk / "llvm-ar", "rcs", partial, objects / "erl_async.o",
                        objects / "erts_alloc_bootstrap.o", *errno_objects], check=True)
        cases.append(("safe-hash", [partial, *libraries[1:]], "safe_hash_init"))
    common = Path(platform["native_afit_start"]["archive_path"])
    partial = work / "without-init.a"
    subprocess.run([sdk / "llvm-ar", "rcs", partial,
                    *(objects / (n + ".o") for n in NAMES if n != "erl_init")], check=True)
    cases.append(("common", [partial if p == common else p for p in libraries], "erts_knytos_early_allocator_prefix"))
    if native_errno:
        partial = work / "without-hash.a"
        subprocess.run([sdk / "llvm-ar", "rcs", partial,
                        *(objects / (n + ".o") for n in NAMES if n != "hash")], check=True)
        cases.append(("hash", [partial if p == common else p for p in libraries], "hash_get"))
    cases.append(("pre-init", [p for p in libraries if p != pre_init], "erts_sys_pre_init"))
    cases.append(("cpu", [p for p in libraries if p != cpu], "erts_pre_early_init_cpu_topology"))
    if native_pollset:
        cases.append(("pollset-cabi", libraries, "knytos_pollset_create"))
    controls = {}
    for label, selected, missing in cases:
        command = [*flags, consumer, "-Wl,--start-group", *selected, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *shlex.split(toolchain["LIBS"]),
                   "-o", work / (label + ".elf")]
        if label == "pollset-cabi":
            command = [p for p in command if str(p) != str(sdk / "libknytos_cabi.a")]
            # The C ABI also supplies _start. Without it, --gc-sections can
            # discard the entire consumer and silently accept every import.
            # Retain the real C entry independently for this omission control.
            command.extend(("-Wl,--undefined=knytos_c_main", "-Wl,--error-limit=0"))
        commands[label] = [str(p) for p in command]
        with (work / (label + ".txt")).open("w") as log:
            status = subprocess.run(command, cwd=out / "build", stdout=log, stderr=subprocess.STDOUT).returncode
        if missing is None:
            if status: raise SystemExit("Real early/global allocator bootstrap did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (label + ".txt")).read_text():
                raise SystemExit("Global allocator omission did not reject: " + label)
            controls[label] = dict(status=status, diagnostic=diagnostic)
    (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
    spec = importlib.util.spec_from_file_location("global_alloc_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Global allocator consumer retained unsupported imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {p: platform["native_afit_start"]["source_provenance"][p]
                  for p in ("erts/emulator/beam/erl_init.c", "erts/emulator/beam/erl_alloc.c")}
    checked_sources = ["erts/emulator/beam/erl_errno_str.c"] if native_errno else []
    if native_safe_hash:
        checked_sources.extend(("erts/emulator/beam/safe_hash.c", "erts/emulator/beam/safe_hash.h"))
    for relative in checked_sources:
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        normalized = []
        for source in (base, current):
            control = subprocess.run(["unifdef", "-UERTS_KNYTOS"], input=source, stdout=subprocess.PIPE)
            if control.returncode not in (0, 1):
                raise SystemExit("Cannot verify nonnative errno source")
            normalized.append(b"\n".join(line.strip() for line in control.stdout.splitlines() if line.strip()))
        if normalized[0] != normalized[1]:
            raise SystemExit("Native patch changed nonnative errno source")
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), nonnative_preserved=True, byte_identical=False,
            object_sha256=digest(objects / (Path(relative).stem + ".o")) if relative.endswith(".c") else None)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p):digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        source_provenance=provenance, native_errno=native_errno, native_safe_hash=native_safe_hash, native_pollset=native_pollset,
        async_byte_identical=True, scheduler_threads_started=False, full_early_init=False,
        include_directories=platform["native_terminal_exit"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (Path(__file__).resolve(),
            ROOT / "ports/erts/tests/global-alloc.c", ROOT / "ports/erts/otp-29.1.2-global-alloc.patch",
            ROOT / "ports/erts/erts_alloc_bootstrap.c", ROOT / "ports/erts/erts_alloc_bootstrap.h")})
    if native_errno:
        result["inputs_sha256"].update({str(p.relative_to(ROOT)):digest(p) for p in (
            ROOT / "ports/erts/otp-29.1.2-errno.patch", ROOT / "ports/erts/tests/errno.c",
            ROOT / "ports/erts/check-format-limits.py", ROOT / "ports/erts/tests/format-limits-host.c")})
        subprocess.run(["python3", ROOT / "ports/erts/check-format-limits.py", "--platform-build", out,
                        "--otp-source", otp_source, "--otp-revision", pin,
                        "--output", work / "format-limits"], check=True)
        result["format_limits"] = json.loads((work / "format-limits/result.json").read_text())
    if native_safe_hash:
        result["inputs_sha256"].update({str(p.relative_to(ROOT)):digest(p) for p in (
            ROOT / "ports/erts/otp-29.1.2-safe-hash.patch", ROOT / "ports/erts/tests/safe-hash.c")})
    if native_pollset:
        result["inputs_sha256"]["ports/erts/tests/pollset.c"] = digest(ROOT / "ports/erts/tests/pollset.c")
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
