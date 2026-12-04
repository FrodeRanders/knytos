#!/usr/bin/env python3
"""Probe the pinned ERTS configure script against the AArch64 Knytos C SDK."""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
OTP_PIN = "d199a49a01a2079afb6f2c5c9ae047cd4555e68d"
TARGET = "aarch64-unknown-knytos"


def capture(*argv):
    return subprocess.check_output(argv, cwd=ROOT, text=True).strip()


def prepare_otp(source, tree):
    command = ["git", "-C", source, "archive", OTP_PIN]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as archive:
        subprocess.run(["tar", "-xf", "-", "-C", tree], stdin=archive.stdout, check=True)
        archive.stdout.close()
        if status := archive.wait():
            raise subprocess.CalledProcessError(status, command)

    config_sub = tree / "make/autoconf/config.sub"
    original = config_sub.read_text()
    anchor = "\tnone)\n\t\t;;\n\tkernel* | msvc* )"
    if original.count(anchor) != 1:
        raise SystemExit("Unexpected config.sub in the pinned OTP tree")
    config_sub.write_text(original.replace(anchor, anchor.replace("none)", "none | knytos)")))
    return config_sub


def prepare_sdk(picolibc, out, native_clock=False):
    control = out / "sdk-control.elf"
    subprocess.run(["python3", ROOT / "ports/libc/build.py", ROOT / "ports/libc/tests/empty.c",
                    "--service-worker" if native_clock else "--worker-libc",
                    "--picolibc-source", picolibc, "--output", control],
                   cwd=ROOT, check=True)
    sdk = out / "sdk"
    picolibc_build = ROOT / "target/c-runtime/picolibc-aarch64-workers-v1"
    shutil.copytree(picolibc_build / "picolibc/include", sdk / "include")
    shutil.copy2(ROOT / "ports/libc/include/knytos.h", sdk / "include/knytos.h")
    shutil.copy2(picolibc_build / "libc.a", sdk)
    shutil.copy2(ROOT / "target/aarch64-unknown-none/release/libknytos_cabi.a", sdk)
    for name in ("bridge.o", "link.x"):
        shutil.copy2(control.with_suffix(".build") / name, sdk)
    host = next(line.removeprefix("host: ") for line in capture("rustc", "-vV").splitlines()
                if line.startswith("host: "))
    tools = Path(capture("rustc", "--print", "sysroot")) / "lib/rustlib" / host / "bin"
    (sdk / "ld.lld").symlink_to(tools / "rust-lld")
    (sdk / "llvm-ar").symlink_to(tools / "llvm-ar")
    (sdk / "llvm-ranlib").symlink_to(tools / "llvm-ar")
    return sdk, control.with_suffix(".build.json")


def prepare_native(source, picolibc, out, tree, sdk):
    """Stage the qualified backend and its full retained-reference link probe."""
    native = out / "native"
    with (out / "native-interface.txt").open("w") as log:
        subprocess.run(["python3", ROOT / "ports/erts/check-interface.py", "--upstream-header",
                        "--otp-source", source, "--picolibc-source", picolibc,
                        "--output", native], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
    interface = json.loads((native / "result.json").read_text())
    include = native / "otp/erts/include/internal"
    shutil.copytree(include, sdk / "include/internal")
    shutil.copy2(native / "libknytos_ethread.a", sdk)
    contract = (native / "contract.c").read_text()
    anchor = "\nint main(void) {\n"
    if contract.count(anchor) != 1:
        raise SystemExit("Unexpected retained-reference consumer")
    (sdk / "ethread-link-check.h").write_text(contract.split(anchor)[0] + "\n")
    # Use the same selected public headers in the exported OTP tree.
    shutil.copy2(include / "ethread.h", tree / "erts/include/internal/ethread.h")
    shutil.copytree(include / "knytos", tree / "erts/include/internal/knytos")
    from build import SOURCES
    backend = tree / "erts/lib_src/knytos"
    backend.mkdir()
    for name in (*SOURCES, *(path.name for path in sorted((ROOT / "ports/erts").glob("*.h")))):
        shutil.copy2(ROOT / "ports/erts" / name, backend / name)
    shutil.copy2(ROOT / "ports/erts/knytos-ethread.m4", tree / "make/autoconf/knytos-ethread.m4")
    patch = ROOT / "ports/erts/otp-29.1.2-native-configure.patch"
    subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input", patch], cwd=tree, check=True)
    # Check the actual Make conditional without pretending a complete OTP
    # Makefile was generated before configure reaches AC_OUTPUT.
    def selected_sources(text, mode, label):
        start = "ETHR_THR_LIB_BASE_DIR=@ETHR_THR_LIB_BASE_DIR@"
        end = "ifneq ($(strip $(CREATE_DIRS)),)"
        if text.count(start) != 1 or text.count(end) != 1:
            raise SystemExit("Unexpected ethread Makefile boundaries")
        fragment = start + text.split(start)[1].split(end)[0]
        fragment = fragment.replace("@ETHR_THR_LIB_BASE_DIR@", mode).replace("@ETHR_X86_SSE2_ASM@", "no")
        makefile = out / (label + ".mk")
        makefile.write_text("ETHR_LIB_NAME=ethread\nUSING_VC=no\n" + fragment +
                            "\n.PHONY: sources\nsources:\n\t@echo $(ETHREAD_LIB_SRC)\n")
        return subprocess.check_output(["make", "--no-print-directory", "-f", makefile, "sources"],
                                       cwd=tree / "erts/lib_src", text=True).split()
    patched = (tree / "erts/lib_src/Makefile.in").read_text()
    original = capture("git", "-C", source, "show", f"{OTP_PIN}:erts/lib_src/Makefile.in")
    native_sources = selected_sources(patched, "knytos", "native-sources")
    if native_sources != ["knytos/" + name for name in SOURCES]:
        raise SystemExit("Native Make source list does not match the qualified archive")
    pthread_sources = selected_sources(patched, "pthread", "pthread-sources")
    if pthread_sources != selected_sources(original, "pthread", "original-pthread-sources"):
        raise SystemExit("Native selection changed the pthread Make source list")
    staged = out / "native-source-build"
    staged.mkdir()
    objects = []
    with (out / "native-source-build.txt").open("w") as log:
        for name in SOURCES:
            obj = staged / Path(name).with_suffix(".o")
            subprocess.run(["clang", *interface["archive"]["compiler_flags"], "-DETHR_KNYTOS",
                            "-c", backend / name, "-o", obj], cwd=ROOT,
                           stdout=log, stderr=subprocess.STDOUT, check=True)
            objects.append(obj)
    staged_archive = out / "libstaged_ethread.a"
    subprocess.run([sdk / "llvm-ar", "rcs", staged_archive, *objects], check=True)
    if hashlib.sha256(staged_archive.read_bytes()).hexdigest() != interface["archive"]["sha256"]:
        raise SystemExit("Staged native sources did not reproduce the qualified archive")
    (out / "native-sources.json").write_text(json.dumps({
        "native": native_sources, "pthread": pthread_sources,
        "staged_archive_sha256": interface["archive"]["sha256"],
    }, indent=2) + "\n")
    return interface


def native_link_controls(out, sdk, toolchain, interface):
    """Reject a missing archive and conflicting backend using the real probe."""
    source = out / "build/knytos-ethread-link.c"
    if not source.exists():
        return None, None  # The genuine configure check itself did not pass.
    elf = source.with_suffix(".elf")
    spec = importlib.util.spec_from_file_location("knytos_libc_build", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(elf)
    nm = (sdk / "llvm-ar").resolve().with_name("llvm-nm")
    symbols = subprocess.check_output([nm, "--defined-only", elf], text=True)
    references = re.findall(r"\bref_(ethr_\w+)\s*$", symbols, re.M)
    expected = interface["functions"] + interface["native_callable_names"]
    if len(references) != len(expected) or set(references) != set(expected):
        raise SystemExit("Autoconf ELF did not retain the complete native interface")
    flags = [*shlex.split(toolchain["CC"]), *shlex.split(toolchain["CFLAGS"]),
             *shlex.split(toolchain["CPPFLAGS"]), "-I../sdk/include/internal", "-I../sdk"]
    controls = {}
    for name, command, expected in (
        ("archive-omitted", [*flags, source, *shlex.split(toolchain["LDFLAGS"]),
                             *shlex.split(toolchain["LIBS"]), "-o", out / "archive-omitted.elf"],
         "undefined symbol: ethr_"),
        ("backend-conflict", [*flags, "-DETHR_PTHREADS=1", "-fsyntax-only", source],
         "Knytos ethread cannot select another thread backend"),
    ):
        log = out / ("reject-" + name + ".txt")
        with log.open("w") as stream:
            result = subprocess.run(command, cwd=out / "build", stdout=stream, stderr=subprocess.STDOUT)
        if result.returncode == 0 or expected not in log.read_text():
            raise SystemExit(f"Native configure rejection control failed: {name}")
        controls[name] = {"status": result.returncode, "diagnostic": expected}
    return controls, {"elf_layout_validated": True, "retained_reference_count": len(references)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--otp-source", type=Path, required=True)
    parser.add_argument("--picolibc-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--native-ethread", action="store_true",
                        help="select and genuinely compile/link the bounded native thread backend")
    parser.add_argument("--native-clock", action="store_true",
                        help="also compile/link the bounded native clock SDK (not a complete sys layer)")
    parser.add_argument("--native-platform", action="store_true",
                        help="select the complete common sys.h and native clock Make routing")
    parser.add_argument("--native-metadata", action="store_true",
                        help="also build pinned host YCF and generate real upstream emulator metadata")
    parser.add_argument("--native-time", action="store_true",
                        help="also adapt common time-supervisor UTC calendars and reject CPU statistics")
    parser.add_argument("--native-pre-init", action="store_true",
                        help="also build and link native platform early thread/clock initialization")
    parser.add_argument("--native-internal", action="store_true",
                        help="also build internal libraries and qualify common CPU pre-initialization")
    parser.add_argument("--native-console", action="store_true",
                        help="also route fixed streams and enforce terminal native CPU preparation")
    parser.add_argument("--native-sleep", action="store_true",
                        help="also route common millisecond sleep through private CQ deadlines")
    parser.add_argument("--native-sys-alloc", action="store_true",
                        help="also build native ordinary/aligned system allocation on the owned C heap")
    parser.add_argument("--native-alcu-init", action="store_true",
                        help="also qualify guarded common allocator utility initialization and native thread fatal routing")
    parser.add_argument("--native-utils", action="store_true",
                        help="also build common utilities/bignums with native opaque vectors and formatting")
    parser.add_argument("--native-alloc-fatal", action="store_true",
                        help="also route common allocator fatal errors through bounded native domain abort")
    parser.add_argument("--native-early-state", action="store_true",
                        help="also qualify guarded common thread-progress/process pre-init and term initialization")
    parser.add_argument("--native-unicode", action="store_true",
                        help="also build and qualify the unchanged common UTF-8 analyzer and caller-owned lists")
    parser.add_argument("--native-afit-start", action="store_true",
                        help="also qualify bounded adaptive-fit startup and retained first carriers")
    parser.add_argument("--native-poll-wake", action="store_true",
                        help="also qualify native I/O interrupt ownership and local allocator stop")
    parser.add_argument("--native-block-alloc", action="store_true",
                        help="also qualify common local block allocation, resize and free")
    parser.add_argument("--native-alloc-prereqs", action="store_true",
                        help="also qualify best/good-fit local allocation and common timer sizing")
    parser.add_argument("--native-terminal-exit", action="store_true",
                        help="also route common exit requests through owner-preserving domain abort")
    parser.add_argument("--native-global-alloc", action="store_true",
                        help="also execute the guarded real early prefix and global allocator bootstrap")
    parser.add_argument("--native-errno", action="store_true",
                        help="also initialize real errno cache and qualify synchronized lookup")
    parser.add_argument("--native-safe-hash", action="store_true",
                        help="also qualify the real common native I/O registry hash")
    parser.add_argument("--native-pollset", action="store_true",
                        help="also qualify the owning native timer-source pollset prerequisite")
    parser.add_argument("--native-check-io", action="store_true",
                        help="also initialize common check-I/O with the restricted native poll backend")
    parser.add_argument("--native-progress-init", action="store_true",
                        help="also construct common thread-progress and thread-queue startup state")
    parser.add_argument("--native-late-startup", action="store_true",
                        help="also execute common topology, late-thread and microstate early setup")
    parser.add_argument("--native-sys-env", action="store_true",
                        help="also prepare native system arguments and the bounded common environment")
    parser.add_argument("--native-sys-init", action="store_true",
                        help="also initialize native headless streams and IEEE floating-point state")
    parser.add_argument("--native-early-init", action="store_true",
                        help="also link the guarded integrated native early_init sequence")
    parser.add_argument("--native-time-core", action="store_true",
                        help="also initialize common ERTS time and support finite native poll deadlines")
    parser.add_argument("--native-math-bifs", action="store_true",
                        help="also qualify all native math BIFs and finite-result errno policy")
    parser.add_argument("--native-env-bifs", action="store_true",
                        help="also qualify environment term conversions and native OS BIF policy")
    parser.add_argument("--native-guard-dispatch", action="store_true",
                        help="also qualify generated guard bindings and binary slicing")
    parser.add_argument("--native-nfunc", action="store_true",
                        help="also qualify inactive native-function wrapper ownership")
    parser.add_argument("--native-code-lifecycle", action="store_true",
                        help="also initialize bounded native code-lifecycle metadata")
    parser.add_argument("--native-literal-scan", action="store_true",
                        help="also qualify bounded native literal-reference scans")
    parser.add_argument("--native-iolist", action="store_true",
                        help="also qualify nonyielding iolist sizing and byte conversion")
    parser.add_argument("--native-tuple-bifs", action="store_true",
                        help="also qualify tuple/list BIFs and pseudo-process memory accounting")
    parser.add_argument("--native-process-values", action="store_true",
                        help="also qualify unpublished pseudo-process dictionary and BIF values")
    parser.add_argument("--native-trace-metadata", action="store_true",
                        help="also qualify partial trace metadata without a managed dispatcher")
    parser.add_argument("--native-io-queue", action="store_true",
                        help="also qualify transactional native binary I/O queues")
    parser.add_argument("--native-value-copy", action="store_true",
                        help="also qualify native value-term copying and interpreter map lookup")
    parser.add_argument("--native-code-storage", action="store_true",
                        help="also initialize native empty catch and code-range storage")
    parser.add_argument("--native-term-core", action="store_true",
                        help="also qualify native term hashes and static map constructors")
    parser.add_argument("--native-bif-core", action="store_true",
                        help="also initialize native BIF traps, OS identity and disabled dynamic loading")
    parser.add_argument("--native-table-core", action="store_true",
                        help="also initialize empty native exports, records, modules, registration and message pools")
    parser.add_argument("--native-atom-core", action="store_true",
                        help="also initialize the native predefined atom table and static binary factory")
    parser.add_argument("--native-code-foundation", action="store_true",
                        help="also initialize the native debugger, code indices and empty fun tables")
    parser.add_argument("--native-post-scheduler", action="store_true",
                        help="also initialize the native topology and GC startup core")
    parser.add_argument("--native-scheduler-layout", action="store_true",
                        help="also construct the complete native scheduler layout without starting threads")
    parser.add_argument("--native-process-core", action="store_true",
                        help="also initialize native filename policy and the empty process table")
    parser.add_argument("--native-vm-foundation", action="store_true",
                        help="also initialize the real pre-scheduler VM foundation")
    parser.add_argument("--clock-sample-age-ms", type=int,
                        help="explicit finite clock sample-age policy for --native-clock")
    args = parser.parse_args()
    if args.native_math_bifs and not args.native_env_bifs:
        parser.error("--native-math-bifs requires --native-env-bifs")
    if args.native_env_bifs and not args.native_guard_dispatch:
        parser.error("--native-env-bifs requires --native-guard-dispatch")
    if args.native_guard_dispatch and not args.native_nfunc:
        parser.error("--native-guard-dispatch requires --native-nfunc")
    if args.native_nfunc and not args.native_code_lifecycle:
        parser.error("--native-nfunc requires --native-code-lifecycle")
    if args.native_code_lifecycle and not args.native_literal_scan:
        parser.error("--native-code-lifecycle requires --native-literal-scan")
    if args.native_literal_scan and not args.native_iolist:
        parser.error("--native-literal-scan requires --native-iolist")
    if args.native_iolist and not args.native_tuple_bifs:
        parser.error("--native-iolist requires --native-tuple-bifs")
    if args.native_tuple_bifs and not args.native_process_values:
        parser.error("--native-tuple-bifs requires --native-process-values")
    if args.native_process_values and not args.native_trace_metadata:
        parser.error("--native-process-values requires --native-trace-metadata")
    if args.native_trace_metadata and not args.native_io_queue:
        parser.error("--native-trace-metadata requires --native-io-queue")
    if args.native_io_queue and not args.native_value_copy:
        parser.error("--native-io-queue requires --native-value-copy")
    if args.native_value_copy and not args.native_code_storage:
        parser.error("--native-value-copy requires --native-code-storage")
    if args.native_code_storage and not args.native_term_core:
        parser.error("--native-code-storage requires --native-term-core")
    if args.native_term_core and not args.native_bif_core:
        parser.error("--native-term-core requires --native-bif-core")
    if args.native_bif_core and not args.native_table_core:
        parser.error("--native-bif-core requires --native-table-core")
    if args.native_table_core and not args.native_atom_core:
        parser.error("--native-table-core requires --native-atom-core")
    if args.native_atom_core and not args.native_code_foundation:
        parser.error("--native-atom-core requires --native-code-foundation")
    if args.native_code_foundation and not args.native_post_scheduler:
        parser.error("--native-code-foundation requires --native-post-scheduler")
    if args.native_post_scheduler and not args.native_scheduler_layout:
        parser.error("--native-post-scheduler requires --native-scheduler-layout")
    if args.native_scheduler_layout and not args.native_process_core:
        parser.error("--native-scheduler-layout requires --native-process-core")
    if args.native_process_core and not args.native_vm_foundation:
        parser.error("--native-process-core requires --native-vm-foundation")
    if args.native_vm_foundation and not args.native_time_core:
        parser.error("--native-vm-foundation requires --native-time-core")
    if args.native_time_core and not args.native_early_init:
        parser.error("--native-time-core requires --native-early-init")
    if args.native_early_init and not args.native_sys_init:
        parser.error("--native-early-init requires --native-sys-init")
    if args.native_sys_init and not args.native_sys_env:
        parser.error("--native-sys-init requires --native-sys-env")
    if args.native_sys_env and not args.native_late_startup:
        parser.error("--native-sys-env requires --native-late-startup")
    if args.native_late_startup and not args.native_progress_init:
        parser.error("--native-late-startup requires --native-progress-init")
    if args.native_progress_init and not args.native_check_io:
        parser.error("--native-progress-init requires --native-check-io")
    if args.native_check_io and not args.native_pollset:
        parser.error("--native-check-io requires --native-pollset")
    if args.native_pollset and not args.native_safe_hash:
        parser.error("--native-pollset requires --native-safe-hash")
    if args.native_safe_hash and not args.native_errno:
        parser.error("--native-safe-hash requires --native-errno")
    if args.native_errno and not args.native_global_alloc:
        parser.error("--native-errno requires --native-global-alloc")
    if args.native_global_alloc and not args.native_terminal_exit:
        parser.error("--native-global-alloc requires --native-terminal-exit")
    if args.native_terminal_exit and not args.native_alloc_prereqs:
        parser.error("--native-terminal-exit requires --native-alloc-prereqs")
    if args.native_alloc_prereqs and not args.native_block_alloc:
        parser.error("--native-alloc-prereqs requires --native-block-alloc")
    if args.native_block_alloc and not args.native_poll_wake:
        parser.error("--native-block-alloc requires --native-poll-wake")
    if args.native_poll_wake and not args.native_afit_start:
        parser.error("--native-poll-wake requires --native-afit-start")
    if args.native_afit_start and not args.native_unicode:
        parser.error("--native-afit-start requires --native-unicode")
    if args.native_unicode and not args.native_early_state:
        parser.error("--native-unicode requires --native-early-state")
    if args.native_early_state and not args.native_alloc_fatal:
        parser.error("--native-early-state requires --native-alloc-fatal")
    if args.native_alloc_fatal and not args.native_utils:
        parser.error("--native-alloc-fatal requires --native-utils")
    if args.native_utils and not args.native_alcu_init:
        parser.error("--native-utils requires --native-alcu-init")
    if args.native_alcu_init and not args.native_sys_alloc:
        parser.error("--native-alcu-init requires --native-sys-alloc")
    if args.native_sys_alloc and not args.native_sleep:
        parser.error("--native-sys-alloc requires --native-sleep")
    if args.native_sleep and not args.native_console:
        parser.error("--native-sleep requires --native-console")
    if args.native_console and not args.native_internal:
        parser.error("--native-console requires --native-internal")
    if args.native_internal and not args.native_pre_init:
        parser.error("--native-internal requires --native-pre-init")
    if args.native_pre_init and not args.native_time:
        parser.error("--native-pre-init requires --native-time")
    if args.native_time and not args.native_metadata:
        parser.error("--native-time requires --native-metadata")
    if args.native_metadata and not args.native_platform:
        parser.error("--native-metadata requires --native-platform")
    if args.native_platform and not args.native_clock:
        parser.error("--native-platform requires --native-clock and --native-ethread")
    if args.native_clock and not args.native_ethread:
        parser.error("--native-clock requires --native-ethread")
    if args.native_clock:
        if args.clock_sample_age_ms is None or not 1 <= args.clock_sample_age_ms <= 2147483647:
            parser.error("--native-clock requires --clock-sample-age-ms=1..2147483647")
    elif args.clock_sample_age_ms is not None:
        parser.error("--clock-sample-age-ms requires --native-clock")
    source = args.otp_source.resolve()
    if capture("git", "-C", source, "rev-parse", "HEAD") != OTP_PIN:
        parser.error("OTP source must be at the pinned 29.1.2 revision")
    out = args.output.resolve()
    if any(ch.isspace() for ch in str(out)):
        parser.error("the pinned OTP configure scripts require an output path without whitespace")
    out.mkdir(parents=True)
    tree, build = out / "otp", out / "build"
    tree.mkdir()
    build.mkdir()
    config_sub = prepare_otp(source, tree)
    sdk, control_manifest = prepare_sdk(args.picolibc_source.resolve(), out, args.native_clock)
    interface = prepare_native(source, args.picolibc_source.resolve(), out, tree, sdk) if args.native_ethread else None
    clock = None
    if args.native_clock:
        from configure_clock import prepare
        clock = prepare(source, args.picolibc_source.resolve(), out, tree, sdk, args.clock_sample_age_ms)
    if args.native_platform:
        from platform_build import prepare
        prepare(tree, metadata=args.native_metadata, native_time=args.native_time,
                native_pre_init=args.native_pre_init, native_internal=args.native_internal,
                native_console=args.native_console, native_sleep=args.native_sleep,
                native_sys_alloc=args.native_sys_alloc, native_alcu_init=args.native_alcu_init,
                native_utils=args.native_utils, native_alloc_fatal=args.native_alloc_fatal,
                native_early_state=args.native_early_state, native_unicode=args.native_unicode, native_afit_start=args.native_afit_start, native_poll_wake=args.native_poll_wake, native_block_alloc=args.native_block_alloc, native_alloc_prereqs=args.native_alloc_prereqs, native_terminal_exit=args.native_terminal_exit, native_global_alloc=args.native_global_alloc, native_errno=args.native_errno, native_safe_hash=args.native_safe_hash, native_check_io=args.native_check_io, native_progress_init=args.native_progress_init, native_late_startup=args.native_late_startup, native_sys_env=args.native_sys_env, native_sys_init=args.native_sys_init, native_early_init=args.native_early_init, native_time_core=args.native_time_core, native_vm_foundation=args.native_vm_foundation, native_process_core=args.native_process_core, native_scheduler_layout=args.native_scheduler_layout, native_post_scheduler=args.native_post_scheduler, native_code_foundation=args.native_code_foundation, native_atom_core=args.native_atom_core, native_table_core=args.native_table_core, native_bif_core=args.native_bif_core, native_term_core=args.native_term_core, native_code_storage=args.native_code_storage, native_value_copy=args.native_value_copy, native_io_queue=args.native_io_queue, native_trace_metadata=args.native_trace_metadata, native_process_values=args.native_process_values, native_tuple_bifs=args.native_tuple_bifs, native_iolist=args.native_iolist, native_literal_scan=args.native_literal_scan, native_code_lifecycle=args.native_code_lifecycle, native_nfunc=args.native_nfunc, native_guard_dispatch=args.native_guard_dispatch, native_env_bifs=args.native_env_bifs, native_math_bifs=args.native_math_bifs)
    if args.native_ethread:
        with (out / "autoconf.txt").open("w") as log:
            subprocess.run(["autoconf", "-I", "../make/autoconf", "-o", "configure", "configure.ac"],
                           cwd=tree / "erts", stdout=log, stderr=subprocess.STDOUT, check=True)
    build_target = capture(tree / "make/autoconf/config.guess")
    command = [tree / "erts/configure", f"--srcdir={tree / 'erts'}", f"--build={build_target}",
               f"--host={TARGET}", "--disable-jit"]
    if args.native_ethread:
        command.extend(("--with-knytos-ethread=../sdk", "--without-termcap"))
    if args.native_clock:
        command.extend(("--with-knytos-clock=../sdk",
                        f"--with-knytos-clock-max-age-ms={args.clock_sample_age_ms}"))
    if args.native_platform:
        command.append("--enable-knytos-platform")
    if args.native_check_io:
        command.append("--enable-knytos-check-io")
    # The SDK paths are relative to the configure directory so Autoconf's
    # shell-expanded argument lists never contain the host repository path.
    toolchain = {
        "ERL_TOP": str(tree),
        "CONFIG_SITE": "/dev/null",
        "CC": "clang --target=aarch64-none-elf --sysroot=../sdk",
        "CXX": "clang++ --target=aarch64-none-elf --sysroot=../sdk",
        "AR": "../sdk/llvm-ar",
        "RANLIB": "../sdk/llvm-ranlib",
        "LD": "../sdk/ld.lld",
        "CFLAGS": "-Os -ffreestanding -fno-builtin -fno-pic -fno-pie -mno-outline-atomics",
        "CPPFLAGS": "-Dmain=knytos_c_main -DKNYTOS_NATIVE_WORKERS -D__STDIO_LOCKING "
                    "-DKNYTOS_WORKER_LIBC -isystem ../sdk/include",
        "CXXFLAGS": "-Os -ffreestanding -fno-pic -fno-pie -mno-outline-atomics",
        "LDFLAGS": "--ld-path=../sdk/ld.lld -nostdlib -Wl,-T,../sdk/link.x,--entry=_start,--gc-sections",
        "LIBS": "-Wl,--start-group ../sdk/bridge.o ../sdk/libknytos_cabi.a ../sdk/libc.a -Wl,--end-group",
    }
    if args.native_clock:
        toolchain["CPPFLAGS"] += " -DKNYTOS_SERVICE_WORKER"
    if args.native_sys_alloc:
        toolchain["CPPFLAGS"] += " -DERTS_KNYTOS_SYS_ALLOC"
    if args.native_utils:
        toolchain["CPPFLAGS"] += " -DERTS_KNYTOS_UTILS"
    if args.native_platform:
        # Generated Make rules run below the configure directory. The SDK must
        # retain its location there too. GNU visibility exposes implemented
        # libc functions such as memrchr, which configure genuinely links.
        toolchain = {name: value.replace("../sdk", str(sdk)) for name, value in toolchain.items()}
        toolchain["CPPFLAGS"] += " -D_GNU_SOURCE"
    env = {name: value for name, value in os.environ.items()
           if not name.startswith(("ac_cv_", "erl_cv_", "erl_xcomp_"))}
    if args.native_time_core:
        toolchain["CPPFLAGS"] += " -DERTS_KNYTOS_TIME_CORE"
    log = out / "configure.txt"
    with log.open("w") as stream:
        result = subprocess.run(command, cwd=build, env=env | toolchain,
                                stdout=stream, stderr=subprocess.STDOUT)
    evidence = {
        "otp_revision": OTP_PIN,
        "config_sub_sha256": hashlib.sha256(config_sub.read_bytes()).hexdigest(),
        "sdk_control_sha256": json.loads(control_manifest.read_text())["sha256"],
        "sdk_sha256": {name: hashlib.sha256((sdk / name).read_bytes()).hexdigest()
                       for name in ("bridge.o", "link.x", "libknytos_cabi.a", "libc.a")},
        "configure_arguments": [str(arg) for arg in command],
        "configure_status": result.returncode,
        "native_interface": interface,
        "toolchain": toolchain,
        "inputs_sha256": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in ([Path(__file__).resolve()] + ([ROOT / "ports/erts/knytos-ethread.m4",
                              ROOT / "ports/erts/otp-29.1.2-native-configure.patch"] if args.native_ethread else []))},
    }
    # Preserve configure's own outcome even if a later qualification control
    # fails. The final write below adds the successful control results.
    if args.native_pollset:
        evidence["inputs_sha256"]["ports/erts/tests/pollset.c"] = hashlib.sha256((ROOT / "ports/erts/tests/pollset.c").read_bytes()).hexdigest()
    if args.native_post_scheduler:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_post_scheduler.h", ROOT / "ports/erts/otp-29.1.2-post-scheduler.patch",
                         ROOT / "ports/erts/platform_post_scheduler.py", ROOT / "ports/erts/tests/post-scheduler.c")})
    if args.native_code_foundation:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_code_foundation.h", ROOT / "ports/erts/otp-29.1.2-code-foundation.patch",
                         ROOT / "ports/erts/platform_code_foundation.py", ROOT / "ports/erts/tests/code-foundation.c")})
    if args.native_atom_core:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_atom_core.h", ROOT / "ports/erts/otp-29.1.2-atom-core.patch",
                         ROOT / "ports/erts/platform_atom_core.py", ROOT / "ports/erts/tests/atom-core.c")})
    if args.native_table_core:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_table_core.h", ROOT / "ports/erts/otp-29.1.2-table-core.patch",
                         ROOT / "ports/erts/platform_table_core.py", ROOT / "ports/erts/tests/table-core.c")})
    if args.native_bif_core:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_bif_core.h", ROOT / "ports/erts/erts_os_info.c", ROOT / "ports/erts/otp-29.1.2-bif-core.patch",
                         ROOT / "ports/erts/platform_bif_core.py", ROOT / "ports/erts/tests/bif-core.c")})
    if args.native_term_core:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_term_core.py", ROOT / "ports/erts/otp-29.1.2-term-core.patch",
                         ROOT / "ports/erts/tests/term-core.c", ROOT / "ports/erts/check-term-reference.py",
                         ROOT / "ports/erts/tests/check-iov-tail.py", ROOT / "ports/erts/tests/term-core-reference.escript",
                         ROOT / "ports/erts/tests/term-core-vectors.h", ROOT / "ports/erts/tests/term-core-vectors.json")})
    if args.native_code_storage:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_code_storage.py", ROOT / "ports/erts/erts_code_storage.h",
                         ROOT / "ports/erts/otp-29.1.2-code-storage.patch", ROOT / "ports/erts/tests/code-storage.c")})
    if args.native_value_copy:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_value_copy.py", ROOT / "ports/erts/otp-29.1.2-value-copy.patch",
                         ROOT / "ports/erts/tests/value-copy.c")})
    if args.native_io_queue:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_io_queue.py", ROOT / "ports/erts/otp-29.1.2-io-queue.patch",
                         ROOT / "ports/erts/tests/io-queue.c")})
    if args.native_trace_metadata:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_trace_metadata.py", ROOT / "ports/erts/erts_trace_metadata.h",
                         ROOT / "ports/erts/otp-29.1.2-trace-metadata.patch", ROOT / "ports/erts/tests/trace-metadata.c")})
    if args.native_process_values:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_process_values.py",
                         ROOT / "ports/erts/otp-29.1.2-process-values.patch", ROOT / "ports/erts/tests/process-values.c")})
    if args.native_tuple_bifs:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_tuple_bifs.py",
                         ROOT / "ports/erts/otp-29.1.2-tuple-bifs.patch", ROOT / "ports/erts/tests/tuple-bifs.c")})
    if args.native_iolist:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_iolist.py",
                         ROOT / "ports/erts/otp-29.1.2-iolist.patch", ROOT / "ports/erts/tests/iolist.c")})
    if args.native_literal_scan:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_literal_scan.py",
                         ROOT / "ports/erts/otp-29.1.2-literal-scan.patch", ROOT / "ports/erts/tests/literal-scan.c")})
    if args.native_code_lifecycle:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_code_lifecycle.py", ROOT / "ports/erts/erts_code_lifecycle.h",
                         ROOT / "ports/erts/otp-29.1.2-code-lifecycle.patch", ROOT / "ports/erts/tests/code-lifecycle.c")})
    if args.native_nfunc:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_nfunc.py", ROOT / "ports/erts/otp-29.1.2-nfunc.patch",
                         ROOT / "ports/erts/tests/nfunc.c")})
    if args.native_guard_dispatch:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_guard_dispatch.py", ROOT / "ports/erts/otp-29.1.2-guard-dispatch.patch",
                         ROOT / "ports/erts/tests/guard-dispatch.c")})
    if args.native_env_bifs:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_env_bifs.py", ROOT / "ports/erts/otp-29.1.2-env-bifs.patch",
                         ROOT / "ports/erts/tests/env-bifs.c")})
    if args.native_math_bifs:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_math_bifs.py", ROOT / "ports/erts/otp-29.1.2-math-bifs.patch",
                         ROOT / "ports/erts/tests/math-bifs.c")})
    (out / "result.json").write_text(json.dumps(evidence, indent=2) + "\n")
    if args.native_ethread:
        evidence["autoconf"] = capture("autoconf", "--version").splitlines()[0]
        evidence["generated_configure_sha256"] = hashlib.sha256((tree / "erts/configure").read_bytes()).hexdigest()
        evidence["native_sdk_sha256"] = {name: hashlib.sha256((sdk / name).read_bytes()).hexdigest()
                                        for name in ("libknytos_ethread.a", "ethread-link-check.h")}
        evidence["native_sources"] = json.loads((out / "native-sources.json").read_text())
        evidence["native_link_controls"], evidence["native_link_check"] = native_link_controls(out, sdk, toolchain, interface)
        for name in ("knytos-ethread-link.c", "knytos-ethread-link.elf"):
            path = build / name
            if path.exists():
                evidence.setdefault("native_link_sha256", {})[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    if args.native_clock:
        from configure_clock import controls, macro_controls, configured_outputs
        evidence["native_clock"] = clock
        if (build / "knytos-clock-link.c").exists():
            evidence["native_clock_link"] = controls(out, sdk, toolchain, args.clock_sample_age_ms)
            evidence["native_clock_macro_controls"] = macro_controls(out, toolchain, args.clock_sample_age_ms)
        elif result.returncode == 0:
            raise SystemExit("Configure succeeded without passing its native clock link check")
        if result.returncode == 0:
            evidence["configured_outputs"] = configured_outputs(out, args.clock_sample_age_ms)
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                         for path in (ROOT / "ports/erts/configure_clock.py",
                                                      ROOT / "ports/erts/knytos-clock.m4",
                                                      ROOT / "ports/erts/otp-29.1.2-clock-configure.patch")})
    if args.native_platform and result.returncode == 0:
        from platform_build import qualify
        evidence["native_platform"] = qualify(out, tree, sdk, toolchain, args.clock_sample_age_ms,
                                              generate_metadata=args.native_metadata, otp_source=source,
                                              native_time=args.native_time, native_pre_init=args.native_pre_init,
                                              native_internal=args.native_internal, otp_pin=OTP_PIN,
                                              native_console=args.native_console, native_sleep=args.native_sleep,
                                              native_sys_alloc=args.native_sys_alloc, native_alcu_init=args.native_alcu_init,
                                              native_utils=args.native_utils, native_alloc_fatal=args.native_alloc_fatal,
                                              native_early_state=args.native_early_state, native_unicode=args.native_unicode, native_afit_start=args.native_afit_start, native_poll_wake=args.native_poll_wake, native_block_alloc=args.native_block_alloc, native_alloc_prereqs=args.native_alloc_prereqs, native_terminal_exit=args.native_terminal_exit, native_global_alloc=args.native_global_alloc, native_errno=args.native_errno, native_safe_hash=args.native_safe_hash, native_pollset=args.native_pollset, native_check_io=args.native_check_io, native_progress_init=args.native_progress_init, native_late_startup=args.native_late_startup, native_sys_env=args.native_sys_env, native_sys_init=args.native_sys_init, native_early_init=args.native_early_init, native_time_core=args.native_time_core, native_vm_foundation=args.native_vm_foundation, native_process_core=args.native_process_core, native_scheduler_layout=args.native_scheduler_layout, native_post_scheduler=args.native_post_scheduler, native_code_foundation=args.native_code_foundation, native_atom_core=args.native_atom_core, native_table_core=args.native_table_core, native_bif_core=args.native_bif_core, native_term_core=args.native_term_core, native_code_storage=args.native_code_storage, native_value_copy=args.native_value_copy, native_io_queue=args.native_io_queue, native_trace_metadata=args.native_trace_metadata, native_process_values=args.native_process_values, native_tuple_bifs=args.native_tuple_bifs, native_iolist=args.native_iolist, native_literal_scan=args.native_literal_scan, native_code_lifecycle=args.native_code_lifecycle, native_nfunc=args.native_nfunc, native_guard_dispatch=args.native_guard_dispatch, native_env_bifs=args.native_env_bifs, native_math_bifs=args.native_math_bifs)
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                         for path in (ROOT / "ports/erts/platform_build.py",
                                                      ROOT / "ports/erts/otp-29.1.2-platform.patch",
                                                      ROOT / "ports/erts/erl_knytos_sys.h",
                                                      ROOT / "ports/erts/erts_time_init.h")})
        if args.native_metadata:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/platform_metadata.py",
                                                          ROOT / "ports/erts/otp-29.1.2-metadata.patch")})
        if args.native_time:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/erts_calendar.c",
                                                          ROOT / "ports/erts/erts_calendar.h",
                                                          ROOT / "ports/erts/platform_time.py",
                                                          ROOT / "ports/erts/otp-29.1.2-time-supervisor.patch")})
        if args.native_pre_init:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/erts_pre_init.c",
                                                          ROOT / "ports/erts/platform_pre_init.py",
                                                          ROOT / "ports/erts/otp-29.1.2-pre-init.patch")})
        if args.native_internal:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/platform_internal.py",
                                                          ROOT / "ports/erts/otp-29.1.2-internal-cpu.patch")})
        if args.native_console:
            evidence["inputs_sha256"]["ports/erts/otp-29.1.2-console-startup.patch"] = hashlib.sha256(
                (ROOT / "ports/erts/otp-29.1.2-console-startup.patch").read_bytes()).hexdigest()
        if args.native_sleep:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/knytos_erts_sleep.h",
                                                          ROOT / "ports/erts/otp-29.1.2-native-sleep.patch")})
        if args.native_sys_alloc:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/erts_sys_alloc.c",
                                                          ROOT / "ports/erts/otp-29.1.2-sys-alloc.patch",
                                                          ROOT / "ports/erts/platform_sys_alloc.py",
                                                          ROOT / "ports/erts/tests/sys-alloc.c")})
        if args.native_alcu_init:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-alcu-init.patch",
                                                          ROOT / "ports/erts/platform_alcu_init.py",
                                                          ROOT / "ports/erts/tests/alcu-init.c")})
        if args.native_utils:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-common-utils.patch",
                                                          ROOT / "ports/erts/platform_utils.py",
                                                          ROOT / "ports/erts/tests/common-utils.c")})
        if args.native_alloc_fatal:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-alloc-fatal.patch",
                                                          ROOT / "ports/erts/platform_alloc_fatal.py",
                                                          ROOT / "ports/erts/ethr_diagnostics.c",
                                                          ROOT / "ports/erts/ethr_diagnostics.h",
                                                          ROOT / "ports/erts/tests/alloc-fatal.c")})
        if args.native_early_state:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-early-state.patch",
                                                          ROOT / "ports/erts/platform_early_state.py",
                                                          ROOT / "ports/erts/tests/early-state.c")})
        if args.native_unicode:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-unicode.patch",
                                                          ROOT / "ports/erts/platform_unicode.py",
                                                          ROOT / "ports/erts/tests/unicode.c")})
        if args.native_afit_start:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-afit-start.patch",
                                                          ROOT / "ports/erts/platform_afit_start.py",
                                                          ROOT / "ports/erts/tests/afit-start.c")})
        if args.native_poll_wake:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-poll-wake.patch",
                                                          ROOT / "ports/erts/platform_poll_wake.py",
                                                          ROOT / "ports/erts/erts_poll_wake.c",
                                                          ROOT / "ports/erts/erts_poll_wake.h",
                                                          ROOT / "ports/erts/tests/poll-wake.c")})
        if args.native_block_alloc:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-block-alloc.patch",
                                                          ROOT / "ports/erts/platform_block_alloc.py",
                                                          ROOT / "ports/erts/erts_assert.c",
                                                          ROOT / "ports/erts/ethr_diagnostics.c",
                                                          ROOT / "ports/erts/ethr_diagnostics.h",
                                                          ROOT / "ports/erts/tests/block-alloc.c")})
        if args.native_alloc_prereqs:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-alloc-prereqs.patch",
                                                          ROOT / "ports/erts/platform_alloc_prereqs.py",
                                                          ROOT / "ports/erts/platform_afit_start.py",
                                                          ROOT / "ports/erts/tests/alloc-prereqs.c")})
        if args.native_terminal_exit:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-terminal-exit.patch",
                                                          ROOT / "ports/erts/platform_terminal_exit.py",
                                                          ROOT / "ports/erts/ethr_diagnostics.c",
                                                          ROOT / "ports/erts/ethr_diagnostics.h",
                                                          ROOT / "ports/erts/tests/terminal-exit.c")})
        if args.native_global_alloc:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-global-alloc.patch",
                                                          ROOT / "ports/erts/platform_global_alloc.py",
                                                          ROOT / "ports/erts/erts_alloc_bootstrap.c",
                                                          ROOT / "ports/erts/erts_alloc_bootstrap.h",
                                                          ROOT / "ports/erts/tests/global-alloc.c")})
        if args.native_errno:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-errno.patch",
                                                          ROOT / "ports/erts/tests/errno.c",
                                                          ROOT / "ports/erts/check-format-limits.py",
                                                          ROOT / "ports/erts/tests/format-limits-host.c")})
        if args.native_safe_hash:
            evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                             for path in (ROOT / "ports/erts/otp-29.1.2-safe-hash.patch",
                                                          ROOT / "ports/erts/tests/safe-hash.c")})
    if args.native_check_io:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_poll_native.c", ROOT / "ports/erts/erts_poll_native.h",
                         ROOT / "ports/erts/otp-29.1.2-check-io.patch", ROOT / "ports/erts/platform_check_io.py",
                         ROOT / "ports/erts/tests/check-io.c")})
    if args.native_progress_init:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_progress_native.h", ROOT / "ports/erts/otp-29.1.2-progress-init.patch",
                         ROOT / "ports/erts/platform_progress_init.py", ROOT / "ports/erts/tests/progress-init.c")})
    if args.native_late_startup:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_late_startup.h", ROOT / "ports/erts/otp-29.1.2-late-startup.patch",
                         ROOT / "ports/erts/platform_late_startup.py", ROOT / "ports/erts/tests/late-startup.c",
                         ROOT / "ports/erts/tests/worker-capacity.c")})
    if args.native_sys_env:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_sys_env.h", ROOT / "ports/erts/erts_sys_env.c",
                         ROOT / "ports/erts/otp-29.1.2-sys-env.patch", ROOT / "ports/erts/platform_sys_env.py",
                         ROOT / "ports/erts/tests/sys-env.c")})
    if args.native_sys_init:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_sys_init.h", ROOT / "ports/erts/erts_sys_init.c",
                         ROOT / "ports/erts/otp-29.1.2-sys-init.patch", ROOT / "ports/erts/platform_sys_init.py",
                         ROOT / "ports/erts/tests/sys-init.c")})
    if args.native_early_init:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_early_init.h", ROOT / "ports/erts/erts_alloc_bootstrap.c",
                         ROOT / "ports/erts/erts_alloc_bootstrap.h", ROOT / "ports/erts/otp-29.1.2-early-init.patch",
                         ROOT / "ports/erts/platform_early_init.py", ROOT / "ports/erts/tests/early-init.c")})
    if args.native_time_core:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_time_core.h", ROOT / "ports/erts/erts_poll_native.c",
                         ROOT / "ports/erts/otp-29.1.2-time-core.patch", ROOT / "ports/erts/platform_time_core.py",
                         ROOT / "ports/erts/tests/time-core.c")})
    if args.native_vm_foundation:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_vm_foundation.h", ROOT / "ports/erts/otp-29.1.2-vm-foundation.patch",
                         ROOT / "ports/erts/platform_vm_foundation.py", ROOT / "ports/erts/tests/vm-foundation.c")})
    if args.native_process_core:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_process_core.h", ROOT / "ports/erts/otp-29.1.2-process-core.patch",
                         ROOT / "ports/erts/platform_process_core.py", ROOT / "ports/erts/tests/process-core.c")})
    if args.native_scheduler_layout:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_scheduler_layout.h", ROOT / "ports/erts/otp-29.1.2-scheduler-layout.patch",
                         ROOT / "ports/erts/platform_scheduler_layout.py", ROOT / "ports/erts/tests/scheduler-layout.c")})
    if args.native_post_scheduler:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_post_scheduler.h", ROOT / "ports/erts/otp-29.1.2-post-scheduler.patch",
                         ROOT / "ports/erts/platform_post_scheduler.py", ROOT / "ports/erts/tests/post-scheduler.c")})
    if args.native_code_foundation:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_code_foundation.h", ROOT / "ports/erts/otp-29.1.2-code-foundation.patch",
                         ROOT / "ports/erts/platform_code_foundation.py", ROOT / "ports/erts/tests/code-foundation.c")})
    if args.native_atom_core:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_atom_core.h", ROOT / "ports/erts/otp-29.1.2-atom-core.patch",
                         ROOT / "ports/erts/platform_atom_core.py", ROOT / "ports/erts/tests/atom-core.c")})
    if args.native_table_core:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_table_core.h", ROOT / "ports/erts/otp-29.1.2-table-core.patch",
                         ROOT / "ports/erts/platform_table_core.py", ROOT / "ports/erts/tests/table-core.c")})
    if args.native_bif_core:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/erts_bif_core.h", ROOT / "ports/erts/erts_os_info.c", ROOT / "ports/erts/otp-29.1.2-bif-core.patch",
                         ROOT / "ports/erts/platform_bif_core.py", ROOT / "ports/erts/tests/bif-core.c")})
    if args.native_term_core:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_term_core.py", ROOT / "ports/erts/otp-29.1.2-term-core.patch",
                         ROOT / "ports/erts/tests/term-core.c", ROOT / "ports/erts/check-term-reference.py",
                         ROOT / "ports/erts/tests/check-iov-tail.py", ROOT / "ports/erts/tests/term-core-reference.escript",
                         ROOT / "ports/erts/tests/term-core-vectors.h", ROOT / "ports/erts/tests/term-core-vectors.json")})
    if args.native_code_storage:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_code_storage.py", ROOT / "ports/erts/erts_code_storage.h",
                         ROOT / "ports/erts/otp-29.1.2-code-storage.patch", ROOT / "ports/erts/tests/code-storage.c")})
    if args.native_value_copy:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_value_copy.py", ROOT / "ports/erts/otp-29.1.2-value-copy.patch",
                         ROOT / "ports/erts/tests/value-copy.c")})
    if args.native_io_queue:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_io_queue.py", ROOT / "ports/erts/otp-29.1.2-io-queue.patch",
                         ROOT / "ports/erts/tests/io-queue.c")})
    if args.native_trace_metadata:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_trace_metadata.py", ROOT / "ports/erts/erts_trace_metadata.h",
                         ROOT / "ports/erts/otp-29.1.2-trace-metadata.patch", ROOT / "ports/erts/tests/trace-metadata.c")})
    if args.native_process_values:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_process_values.py",
                         ROOT / "ports/erts/otp-29.1.2-process-values.patch", ROOT / "ports/erts/tests/process-values.c")})
    if args.native_tuple_bifs:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_tuple_bifs.py",
                         ROOT / "ports/erts/otp-29.1.2-tuple-bifs.patch", ROOT / "ports/erts/tests/tuple-bifs.c")})
    if args.native_iolist:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_iolist.py",
                         ROOT / "ports/erts/otp-29.1.2-iolist.patch", ROOT / "ports/erts/tests/iolist.c")})
    if args.native_literal_scan:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_literal_scan.py",
                         ROOT / "ports/erts/otp-29.1.2-literal-scan.patch", ROOT / "ports/erts/tests/literal-scan.c")})
    if args.native_code_lifecycle:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_code_lifecycle.py", ROOT / "ports/erts/erts_code_lifecycle.h",
                         ROOT / "ports/erts/otp-29.1.2-code-lifecycle.patch", ROOT / "ports/erts/tests/code-lifecycle.c")})
    if args.native_nfunc:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_nfunc.py", ROOT / "ports/erts/otp-29.1.2-nfunc.patch",
                         ROOT / "ports/erts/tests/nfunc.c")})
    if args.native_guard_dispatch:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_guard_dispatch.py", ROOT / "ports/erts/otp-29.1.2-guard-dispatch.patch",
                         ROOT / "ports/erts/tests/guard-dispatch.c")})
    if args.native_env_bifs:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_env_bifs.py", ROOT / "ports/erts/otp-29.1.2-env-bifs.patch",
                         ROOT / "ports/erts/tests/env-bifs.c")})
    if args.native_math_bifs:
        evidence["inputs_sha256"].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "ports/erts/platform_math_bifs.py", ROOT / "ports/erts/otp-29.1.2-math-bifs.patch",
                         ROOT / "ports/erts/tests/math-bifs.c")})
    (out / "result.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(f"ERTS configure exited {result.returncode}. See {log}")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
