"""Qualify actual common check-I/O initialization and the native poll API."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qualify_check_io(out, tree, sdk, toolchain, platform, otp_source, pin):
    work = out / "check-io"
    work.mkdir()
    objects = tree / "erts/emulator/obj/aarch64-unknown-knytos/opt/emu"
    archive = work / "libknytos_erts_check_io.a"
    native, common = objects / "erts_poll_native.o", objects / "erl_check_io.o"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, common, native], check=True)
    original = platform["common_preflight"]["erl_init.c"]["command"]
    flags = original[:original.index("-c")]
    commands = {}
    for name, source, extra in (
            ("native", tree / "erts/emulator/sys/knytos/erts_poll_native.c", ["-std=c11", "-Wextra"]),
            ("common", tree / "erts/emulator/sys/common/erl_check_io.c", []),
            ("fixture", ROOT / "ports/erts/tests/check-io.c", ["-std=c11", "-Wextra"])):
        command = [*flags, *extra, "-c", source, "-o", work / (name + ".o")]
        commands[name + "-strict"] = [str(p) for p in command]
        with (work / (name + "-strict.txt")).open("w") as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
    consumer = work / "consumer.c"
    consumer.write_text('''#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_thr_progress.h"
#include "erl_check_io.h"
#include "erts_alloc_bootstrap.h"
#include "erts_poll_native.h"
_Static_assert(sizeof(ErtsSysFdType)==8,"native source identity width");
#if defined(UNIX) || defined(__WIN32__) || ERTS_POLL_USE_SELECT || ERTS_POLL_USE_POLL || ERTS_POLL_USE_KERNEL_POLL
#error "foreign native poll backend selection"
#endif
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile initialize)(int*,char**) = erts_init_check_io;
static void (*volatile poll_init)(int*) = erts_poll_init;
static ErtsPollSet *(*volatile create)(int) = erts_poll_create_pollset;
static ErtsPollEvents (*volatile control)(ErtsPollSet*,ErtsSysFdType,ErtsPollOp,ErtsPollEvents,int*) = erts_poll_control;
static int (*volatile wait_poll)(ErtsPollSet*,ErtsPollResFd*,int*,ErtsThrPrgrData*,ErtsMonotonicTime) = erts_poll_wait;
static void (*volatile interrupt)(ErtsPollSet*,int) = erts_poll_interrupt;
static int (*volatile max_fds)(void) = erts_poll_max_fds;
static void (*volatile poll_info)(ErtsPollSet*,ErtsPollInfo*) = erts_poll_info;
static void (*volatile selected)(ErtsPollSet*,ErtsPollEvents*,int) = erts_poll_get_selected_events;
static struct erts_poll_thread *(*volatile associate)(int,ErtsThrPrgrData*) = erts_create_pollset_thread;
static void (*volatile common_interrupt)(struct erts_poll_thread*,int) = erts_check_io_interrupt;
int main(void) { return !bootstrap || !initialize || !poll_init || !create || !control || !wait_poll || !interrupt || !max_fds || !poll_info || !selected || !associate || !common_interrupt; }
''')
    previous = [Path(p) for p in platform["native_global_alloc"]["dependencies_sha256"]]
    libraries = [archive, *previous]
    without_native = work / "without-native.a"
    without_common = work / "without-common.a"
    subprocess.run([sdk / "llvm-ar", "rcs", without_native, common], check=True)
    subprocess.run([sdk / "llvm-ar", "rcs", without_common, native], check=True)
    controls = {}
    cases = [("consumer", libraries, None),
             ("native", [without_native, *previous], "erts_poll_init"),
             ("common", [without_common, *previous], "erts_init_check_io"),
             ("bootstrap", [archive, *previous[1:]], "erts_knytos_bootstrap_allocators"),
             ("cabi", libraries, "knytos_pollset_create")]
    for name, selected_libraries, missing in cases:
        sdk_libs = shlex.split(toolchain["LIBS"])
        if name == "cabi":
            sdk_libs = [p for p in sdk_libs if p != str(sdk / "libknytos_cabi.a")]
        command = [*flags, consumer, "-Wl,--start-group", *selected_libraries, "-Wl,--end-group",
                   *shlex.split(toolchain["LDFLAGS"]), *sdk_libs, "-o", work / (name + ".elf")]
        if name == "cabi":
            command.extend(("-Wl,--undefined=knytos_c_main", "-Wl,--error-limit=0"))
        commands[name] = [str(p) for p in command]
        # Keep the failed command as well as its diagnostics on qualification rejection.
        (work / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        with (work / (name + ".txt")).open("w") as log:
            status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
        if missing is None:
            if status:
                raise SystemExit("Common check-I/O and native poll consumer did not link")
        else:
            diagnostic = "undefined symbol: " + missing
            if not status or diagnostic not in (work / (name + ".txt")).read_text():
                raise SystemExit("Check-I/O omission did not reject: " + name)
            controls[name] = dict(status=status, diagnostic=diagnostic)
    spec = importlib.util.spec_from_file_location("check_io_elf", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(work / "consumer.elf")
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    undefined = subprocess.check_output([nm, "-u", work / "consumer.elf"], text=True)
    imports = [line.split() for line in undefined.splitlines() if line.strip()]
    if any(parts != ["w", "getentropy"] for parts in imports):
        raise SystemExit("Native check-I/O consumer retained strong imports")
    (work / "undefined.txt").write_text(undefined)
    provenance = {}
    for relative in ("erts/emulator/sys/common/erl_check_io.c", "erts/emulator/sys/common/erl_poll.h"):
        base = subprocess.check_output(["git", "-C", otp_source, "show", pin + ":" + relative])
        current = (tree / relative).read_bytes()
        normalized = []
        for data in (base, current):
            result = subprocess.run(["unifdef", "-UERTS_KNYTOS", "-UERTS_KNYTOS_CHECK_IO"],
                                    input=data, capture_output=True)
            if result.returncode not in (0, 1):
                raise SystemExit("Could not qualify nonnative check-I/O source")
            normalized.append(re.sub(rb"\s+", b"", result.stdout))
        if normalized[0] != normalized[1]:
            raise SystemExit("Native check-I/O patch changed nonnative source: " + relative)
        provenance[relative] = dict(base_sha256=hashlib.sha256(base).hexdigest(),
            sha256=digest(tree / relative), nonnative_preserved=True,
            object_sha256=digest(common) if relative.endswith(".c") else None)
    result = dict(archive_path=str(archive), archive_sha256=digest(archive),
        dependencies_sha256={str(p): digest(p) for p in libraries}, negative_controls=controls,
        sdk_weak_imports=imports, consumer_elf_sha256=digest(work / "consumer.elf"),
        source_provenance=provenance, common_init_linked=True, common_init_executed=False,
        finite_runtime_clock_deadlines=False, managed_pollers=False, driver_dispatch=False,
        include_directories=platform["native_global_alloc"]["include_directories"],
        inputs_sha256={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT / "ports/erts/erts_poll_native.c",
            ROOT / "ports/erts/erts_poll_native.h", ROOT / "ports/erts/otp-29.1.2-check-io.patch",
            ROOT / "ports/erts/tests/check-io.c", ROOT / "ports/libc/include/knytos.h",
            ROOT / "crates/knytos-cabi/src/pollset.rs")})
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
