"""Stage the native sys header and qualify generated emulator clock rules."""

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
TARGET = "aarch64-unknown-knytos"
CLOCK_SOURCES = ("erts_monotonic.c", "erts_system_time.c", "erts_time_init.c")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(tree, metadata=False, native_time=False, native_pre_init=False, native_internal=False,
            native_console=False, native_sleep=False, native_sys_alloc=False, native_alcu_init=False,
            native_utils=False, native_alloc_fatal=False, native_early_state=False, native_unicode=False, native_afit_start=False, native_poll_wake=False, native_block_alloc=False, native_alloc_prereqs=False, native_terminal_exit=False, native_global_alloc=False, native_errno=False, native_safe_hash=False, native_check_io=False, native_progress_init=False, native_late_startup=False, native_sys_env=False, native_sys_init=False, native_early_init=False, native_time_core=False, native_vm_foundation=False, native_process_core=False, native_scheduler_layout=False, native_post_scheduler=False, native_code_foundation=False, native_atom_core=False, native_table_core=False, native_bif_core=False, native_term_core=False, native_code_storage=False, native_value_copy=False, native_io_queue=False, native_trace_metadata=False, native_process_values=False, native_tuple_bifs=False, native_iolist=False, native_literal_scan=False, native_code_lifecycle=False, native_nfunc=False, native_guard_dispatch=False, native_env_bifs=False, native_math_bifs=False):
    platform = tree / "erts/emulator/sys/knytos"
    platform.mkdir()
    for name in (*CLOCK_SOURCES, "erl_knytos_sys.h", "erts_monotonic.h", "erts_system_time.h",
                 "erts_clock_platform.h", "erts_time_init.h"):
        shutil.copy2(ROOT / "ports/erts" / name, platform)
    subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                    ROOT / "ports/erts/otp-29.1.2-platform.patch"], cwd=tree, check=True)
    if metadata:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-metadata.patch"], cwd=tree, check=True)
    if native_time:
        for name in ("erts_calendar.c", "erts_calendar.h"):
            shutil.copy2(ROOT / "ports/erts" / name, platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-time-supervisor.patch"], cwd=tree, check=True)
    if native_pre_init:
        shutil.copy2(ROOT / "ports/erts/erts_pre_init.c", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-pre-init.patch"], cwd=tree, check=True)
    if native_internal:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-internal-cpu.patch"], cwd=tree, check=True)
    if native_console:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-console-startup.patch"], cwd=tree, check=True)
    if native_sleep:
        shutil.copy2(ROOT / "ports/erts/knytos_erts_sleep.h", tree / "erts/lib_src/common")
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-native-sleep.patch"], cwd=tree, check=True)
    if native_sys_alloc:
        shutil.copy2(ROOT / "ports/erts/erts_sys_alloc.c", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-sys-alloc.patch"], cwd=tree, check=True)
    if native_alcu_init:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-alcu-init.patch"], cwd=tree, check=True)
    if native_utils:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-common-utils.patch"], cwd=tree, check=True)
    if native_alloc_fatal:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-alloc-fatal.patch"], cwd=tree, check=True)
    if native_early_state:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-early-state.patch"], cwd=tree, check=True)

    if native_unicode:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-unicode.patch"], cwd=tree, check=True)
    if native_afit_start:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-afit-start.patch"], cwd=tree, check=True)
    if native_poll_wake:
        for name in ("erts_poll_wake.c", "erts_poll_wake.h"):
            shutil.copy2(ROOT / "ports/erts" / name, platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-poll-wake.patch"], cwd=tree, check=True)
    if native_block_alloc:
        shutil.copy2(ROOT / "ports/erts/erts_assert.c", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-block-alloc.patch"], cwd=tree, check=True)
    if native_alloc_prereqs:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-alloc-prereqs.patch"], cwd=tree, check=True)
    if native_terminal_exit:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-terminal-exit.patch"], cwd=tree, check=True)
    if native_global_alloc:
        for name in ("erts_alloc_bootstrap.c", "erts_alloc_bootstrap.h"):
            shutil.copy2(ROOT / "ports/erts" / name, platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-global-alloc.patch"], cwd=tree, check=True)

    if native_errno:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-errno.patch"], cwd=tree, check=True)

    if native_safe_hash:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-safe-hash.patch"], cwd=tree, check=True)

    if native_check_io:
        for name in ("erts_poll_native.c", "erts_poll_native.h"):
            shutil.copy2(ROOT / "ports/erts" / name, platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-check-io.patch"], cwd=tree, check=True)

    if native_progress_init:
        shutil.copy2(ROOT / "ports/erts/erts_progress_native.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-progress-init.patch"], cwd=tree, check=True)

    if native_late_startup:
        shutil.copy2(ROOT / "ports/erts/erts_late_startup.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-late-startup.patch"], cwd=tree, check=True)

    if native_sys_env:
        for name in ("erts_sys_env.c", "erts_sys_env.h"):
            shutil.copy2(ROOT / "ports/erts" / name, platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-sys-env.patch"], cwd=tree, check=True)

    if native_sys_init:
        for name in ("erts_sys_init.c", "erts_sys_init.h"):
            shutil.copy2(ROOT / "ports/erts" / name, platform)
        shutil.copy2(tree / "erts/emulator/sys/unix/sys_float.c", platform / "sys_float.c")
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-sys-init.patch"], cwd=tree, check=True)

    if native_early_init:
        shutil.copy2(ROOT / "ports/erts/erts_early_init.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-early-init.patch"], cwd=tree, check=True)

    if native_time_core:
        shutil.copy2(ROOT / "ports/erts/erts_time_core.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-time-core.patch"], cwd=tree, check=True)

    if native_vm_foundation:
        shutil.copy2(ROOT / "ports/erts/erts_vm_foundation.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-vm-foundation.patch"], cwd=tree, check=True)

    if native_process_core:
        shutil.copy2(ROOT / "ports/erts/erts_process_core.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-process-core.patch"], cwd=tree, check=True)

    if native_scheduler_layout:
        shutil.copy2(ROOT / "ports/erts/erts_scheduler_layout.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-scheduler-layout.patch"], cwd=tree, check=True)

    if native_post_scheduler:
        shutil.copy2(ROOT / "ports/erts/erts_post_scheduler.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-post-scheduler.patch"], cwd=tree, check=True)

    if native_code_foundation:
        shutil.copy2(ROOT / "ports/erts/erts_code_foundation.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-code-foundation.patch"], cwd=tree, check=True)

    if native_atom_core:
        shutil.copy2(ROOT / "ports/erts/erts_atom_core.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-atom-core.patch"], cwd=tree, check=True)

    if native_table_core:
        shutil.copy2(ROOT / "ports/erts/erts_table_core.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-table-core.patch"], cwd=tree, check=True)

    if native_bif_core:
        for name in ("erts_bif_core.h", "erts_os_info.c"):
            shutil.copy2(ROOT / "ports/erts" / name, platform)
        shutil.copy2(tree / "erts/emulator/sys/unix/erl_unix_sys_ddll.c", platform / "erts_sys_ddll.c")
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-bif-core.patch"], cwd=tree, check=True)

    if native_term_core:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-term-core.patch"], cwd=tree, check=True)
    if native_code_storage:
        shutil.copy2(ROOT / "ports/erts/erts_code_storage.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-code-storage.patch"], cwd=tree, check=True)
    if native_value_copy:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-value-copy.patch"], cwd=tree, check=True)
    if native_io_queue:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-io-queue.patch"], cwd=tree, check=True)
    if native_trace_metadata:
        shutil.copy2(ROOT / "ports/erts/erts_trace_metadata.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-trace-metadata.patch"], cwd=tree, check=True)
    if native_process_values:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-process-values.patch"], cwd=tree, check=True)
    if native_tuple_bifs:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-tuple-bifs.patch"], cwd=tree, check=True)
    if native_iolist:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-iolist.patch"], cwd=tree, check=True)
    if native_literal_scan:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-literal-scan.patch"], cwd=tree, check=True)
    if native_code_lifecycle:
        shutil.copy2(ROOT / "ports/erts/erts_code_lifecycle.h", platform)
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-code-lifecycle.patch"], cwd=tree, check=True)
    if native_nfunc:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-nfunc.patch"], cwd=tree, check=True)
    if native_guard_dispatch:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-guard-dispatch.patch"], cwd=tree, check=True)
    if native_env_bifs:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-env-bifs.patch"], cwd=tree, check=True)
    if native_math_bifs:
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "--input",
                        ROOT / "ports/erts/otp-29.1.2-math-bifs.patch"], cwd=tree, check=True)


def qualify(out, tree, sdk, toolchain, age_ms, generate_metadata=False, otp_source=None, native_time=False,
            native_pre_init=False, native_internal=False, otp_pin=None, native_console=False, native_sleep=False,
            native_sys_alloc=False, native_alcu_init=False, native_utils=False, native_alloc_fatal=False,
            native_early_state=False, native_unicode=False, native_afit_start=False, native_poll_wake=False, native_block_alloc=False, native_alloc_prereqs=False, native_terminal_exit=False, native_global_alloc=False, native_errno=False, native_safe_hash=False, native_pollset=False, native_check_io=False, native_progress_init=False, native_late_startup=False, native_sys_env=False, native_sys_init=False, native_early_init=False, native_time_core=False, native_vm_foundation=False, native_process_core=False, native_scheduler_layout=False, native_post_scheduler=False, native_code_foundation=False, native_atom_core=False, native_table_core=False, native_bif_core=False, native_term_core=False, native_code_storage=False, native_value_copy=False, native_io_queue=False, native_trace_metadata=False, native_process_values=False, native_tuple_bifs=False, native_iolist=False, native_literal_scan=False, native_code_lifecycle=False, native_nfunc=False, native_guard_dispatch=False, native_env_bifs=False, native_math_bifs=False):
    work = out / "platform"
    work.mkdir()
    build = out / "build"
    # Relocate AC_OUTPUT products to OTP's native in-tree Make layout. No
    # replacement common header, generated BEAM code or platform stub is used.
    mappings = {
        build / TARGET: tree / "erts" / TARGET,
        build / "include" / TARGET: tree / "erts/include" / TARGET,
        build / "include/internal" / TARGET: tree / "erts/include/internal" / TARGET,
        build / "emulator" / TARGET: tree / "erts/emulator" / TARGET,
        out / "make" / TARGET: tree / "make" / TARGET,
    }
    if native_internal:
        mappings[build / "lib_src" / TARGET] = tree / "erts/lib_src" / TARGET
    staged = {}
    for source, destination in mappings.items():
        shutil.copytree(source, destination, dirs_exist_ok=True)
        for path in source.rglob("*"):
            if path.is_file():
                staged[str((destination / path.relative_to(source)).relative_to(tree))] = digest(path)
    # The top-level configure normally renders this logging-only template.
    # Verbosity is explicit; no target feature/configuration is synthesized.
    output = (tree / "make/output.mk.in").read_text()
    if output.count("@DEFAULT_VERBOSITY@") != 1:
        raise SystemExit("Unexpected OTP output template")
    (tree / "make/output.mk").write_text(output.replace("@DEFAULT_VERBOSITY@", "1"))
    generated = f"{TARGET}/opt/emu/GENERATED"
    command = ["make", "--no-print-directory", "-f", f"{TARGET}/Makefile",
               f"ERL_TOP={tree}", f"TARGET={TARGET}", "TYPE=opt", "FLAVOR=emu", "V=1",
               "ERTS_SKIP_DEPEND=true", "-o", generated,
               "-o", f"{TARGET}/gen_git_version.mk", "knytos-clock-objects"]
    metadata = None
    if generate_metadata:
        from platform_metadata import generate
        metadata = generate(out, tree, otp_source)
        index = command.index(generated)
        del command[index - 1:index + 1]
    if native_pre_init:
        command.append("knytos-pre-init-object")
    if native_internal:
        command.append("knytos-cpu-topology-object")
    if native_sys_alloc:
        command.append("knytos-sys-alloc-objects")
    if native_alcu_init:
        command.append("knytos-alcu-init-objects")
    if native_utils:
        command.append("knytos-utils-objects")
    if native_early_state:
        command.append("knytos-early-state-objects")
    if native_unicode:
        command.append("knytos-unicode-object")
    if native_afit_start:
        command.append("knytos-afit-start-objects")
    if native_poll_wake:
        command.append("knytos-poll-wake-object")
    if native_block_alloc:
        command.append("knytos-block-alloc-objects")
    if native_alloc_prereqs:
        command.append("knytos-alloc-prereqs-objects")
    if native_global_alloc:
        command.append("knytos-global-alloc-objects")
    if native_errno:
        command.append("knytos-errno-object")
    if native_safe_hash:
        command.append("knytos-safe-hash-object")
    if native_check_io:
        command.append("knytos-check-io-objects")
    if native_progress_init:
        command.append("knytos-progress-object")
    if native_late_startup:
        command.append("knytos-late-startup-objects")
    if native_sys_env:
        command.append("knytos-sys-env-objects")
    if native_sys_init:
        command.append("knytos-sys-init-objects")
    if native_early_init:
        command.append("knytos-early-init-objects")
    if native_vm_foundation:
        command.append("knytos-vm-foundation-objects")
    if native_process_core:
        command.append("knytos-process-core-objects")
    if native_scheduler_layout:
        command.append("knytos-scheduler-layout-objects")
    if native_post_scheduler:
        command.append("knytos-post-scheduler-objects")
    if native_code_foundation:
        command.append("knytos-code-foundation-objects")
    if native_atom_core:
        command.append("knytos-atom-core-objects")
    if native_table_core:
        command.append("knytos-table-core-objects")
    if native_bif_core:
        command.append("knytos-bif-core-objects")
    if native_term_core:
        command.append("knytos-term-core-objects")
    if native_code_storage:
        command.append("knytos-code-storage-objects")
    if native_value_copy:
        command.append("knytos-value-copy-objects")
    if native_io_queue:
        command.append("knytos-io-queue-objects")
    if native_trace_metadata:
        command.append("knytos-trace-metadata-objects")
    if native_process_values:
        command.append("knytos-process-values-objects")
    if native_tuple_bifs:
        command.append("knytos-tuple-bifs-objects")
    if native_iolist:
        command.append("knytos-iolist-objects")
    if native_literal_scan:
        command.append("knytos-literal-scan-objects")
    if native_code_lifecycle:
        command.append("knytos-code-lifecycle-objects")
    if native_nfunc:
        command.append("knytos-nfunc-objects")
    if native_guard_dispatch:
        command.append("knytos-guard-dispatch-objects")
    if native_env_bifs:
        command.append("knytos-env-bifs-objects")
    if native_math_bifs:
        command.append("knytos-math-bifs-objects")
    with (work / "make.txt").open("w") as log:
        result = subprocess.run(command, cwd=tree / "erts/emulator",
                                stdout=log, stderr=subprocess.STDOUT)
    (work / "make-command.json").write_text(json.dumps(command, indent=2) + "\n")
    if result.returncode:
        raise SystemExit(f"Native clock Make build failed; see {work / 'make.txt'}")
    sources = (*CLOCK_SOURCES, "erts_calendar.c") if native_time else CLOCK_SOURCES
    objects = [tree / "erts/emulator/obj" / TARGET / "opt/emu" / Path(name).with_suffix(".o")
               for name in sources]
    archive = work / "libknytos_erts_clock.a"
    subprocess.run([sdk / "llvm-ar", "rcs", archive, *objects], check=True)
    # Use the actual generated Makefile for selection inspection too. The
    # standalone clocks do not consume generated BEAM code or the whole-VM
    # dependency scan; -o names those exclusions without fabricating files.
    inspection = work / "inspect.mk"
    inspection.write_text(".PHONY: knytos-inspect\nknytos-inspect:\n"
                          "\t@echo $(ERLANG_OSTYPE)\n\t@echo $(OPSYS)\n"
                          "\t@echo $(OS_OBJS)\n\t@echo drivers=$(DRV_OBJS)\n")
    target_count = (1 + int(native_pre_init) + int(native_internal) + int(native_sys_alloc)
                    + int(native_alcu_init) + int(native_utils) + int(native_early_state) + int(native_unicode) + int(native_afit_start) + int(native_poll_wake) + int(native_block_alloc) + int(native_alloc_prereqs) + int(native_global_alloc) + int(native_errno) + int(native_safe_hash) + int(native_check_io) + int(native_progress_init) + int(native_late_startup) + int(native_sys_env) + int(native_sys_init) + int(native_early_init) + int(native_vm_foundation) + int(native_process_core) + int(native_scheduler_layout) + int(native_post_scheduler) + int(native_code_foundation) + int(native_atom_core) + int(native_table_core) + int(native_bif_core) + int(native_term_core) + int(native_code_storage) + int(native_value_copy) + int(native_io_queue) + int(native_trace_metadata) + int(native_process_values) + int(native_tuple_bifs) + int(native_iolist) + int(native_literal_scan) + int(native_code_lifecycle) + int(native_nfunc) + int(native_guard_dispatch) + int(native_env_bifs) + int(native_math_bifs))
    inspect = command[:-target_count] + ["-f", inspection, "knytos-inspect"]
    selection = subprocess.check_output(inspect, cwd=tree / "erts/emulator", text=True)
    (work / "selection.txt").write_text(selection)
    rows = selection.splitlines()
    expected = [str(path.relative_to(tree / "erts/emulator")) for path in objects]
    if native_pre_init:
        expected.append(f"obj/{TARGET}/opt/emu/erts_pre_init.o")
    if native_sys_alloc:
        expected.append(f"obj/{TARGET}/opt/emu/erts_sys_alloc.o")
    if native_check_io:
        expected.extend(f"obj/{TARGET}/opt/emu/{name}.o" for name in ("erl_check_io", "erts_poll_native"))
    elif native_poll_wake:
        expected.append(f"obj/{TARGET}/opt/emu/erts_poll_wake.o")
    if native_block_alloc:
        expected.append(f"obj/{TARGET}/opt/emu/erts_assert.o")
    if native_global_alloc:
        expected.append(f"obj/{TARGET}/opt/emu/erts_alloc_bootstrap.o")
    if native_sys_env:
        expected.append(f"obj/{TARGET}/opt/emu/erts_sys_env.o")
    if native_sys_init:
        expected.extend(f"obj/{TARGET}/opt/emu/{name}.o" for name in ("erts_sys_init", "sys_float"))
    if rows[:2] != ["knytos", "knytos"] or rows[2].split() != expected or rows[3] != "drivers=":
        raise SystemExit("Generated Make did not select exactly the implemented native platform sources")
    includes = [tree / "erts" / TARGET, tree / "erts/emulator/beam", tree / "erts/emulator/sys/knytos",
                tree / "erts/emulator/sys/common", tree / "erts/include", tree / "erts/include" / TARGET,
                tree / "erts/include/internal", tree / "erts/include/internal" / TARGET, sdk / "clock"]
    flags = [*shlex.split(toolchain["CC"]), "-std=gnu23", *shlex.split(toolchain["CFLAGS"]),
             *shlex.split(toolchain["CPPFLAGS"]), "-Wall", "-Werror", "-DHAVE_CONFIG_H", "-DUSE_THREADS"]
    for include in includes:
        flags.extend(("-I", str(include)))
    original = (sdk / "clock/erts_time_contract.h").read_text()
    record = original.split("typedef struct {", 1)[1].split("} ErtsSysInitTimeResult;", 1)[0]
    contract = ('#include "config.h"\n#include "sys.h"\n#include "erts_time_init.h"\n'
                '#include "clock-link-check.h"\n'
                '#if defined(UNIX) || defined(_ERL_UNIX_SYS_H) || defined(KNYTOS_ERTS_TIME_CONTRACT_PROBE)\n'
                '#error "Native consumer selected a substitute sys or time record"\n#endif\n'
                'typedef struct {' + record + '} ExpectedTimeResult;\n')
    spec = importlib.util.spec_from_file_location("erts_pinned_time_check", ROOT / "ports/erts/check-time-init.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    for property in ("sizeof", "_Alignof"):
        contract += (f'_Static_assert({property}(ErtsSysInitTimeResult) == {property}(ExpectedTimeResult), '
                     '"Native time record layout mismatch");\n')
    for field in checker.FIELDS:
        contract += (f'_Static_assert(offsetof(ErtsSysInitTimeResult, {field}) == '
                     f'offsetof(ExpectedTimeResult, {field}), "Native time record offset mismatch");\n'
                     f'_Static_assert(__builtin_types_compatible_p(__typeof__(((ErtsSysInitTimeResult *)0)->{field}), '
                     f'__typeof__(((ExpectedTimeResult *)0)->{field})), "Native time record field mismatch");\n')
    from configure_clock import FUNCTIONS
    contract += "int main(void) { return " + " || ".join(f"ref_{name} == 0" for name in FUNCTIONS) + "; }\n"
    consumer = work / "consumer.c"
    consumer.write_text(contract)
    elf = work / "consumer.elf"
    with (work / "consumer.txt").open("w") as log:
        subprocess.run([*flags, f"-DERTS_KNYTOS_CLOCK_MAX_AGE_MS={age_ms}", "-MD", "-MF",
                        work / "consumer.d", consumer, archive, *shlex.split(toolchain["LDFLAGS"]),
                        *shlex.split(toolchain["LIBS"]), "-o", elf],
                       cwd=out / "build", stdout=log, stderr=subprocess.STDOUT, check=True)
    spec = importlib.util.spec_from_file_location("erts_platform_elf_check", ROOT / "ports/libc/build.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.check_elf(elf)
    dependencies = (work / "consumer.d").read_text().replace("\\\n", " ").split(":", 1)[1].split()
    required = [tree / "erts/emulator/beam/sys.h", tree / "erts/emulator/beam/erl_threads.h",
                tree / "erts/emulator/sys/knytos/erl_knytos_sys.h", tree / "erts/include/internal/ethread.h"]
    if not all(str(path) in dependencies for path in required) or any(
            Path(path).name in ("erl_unix_sys.h", "erl_win_sys.h", "erts_time_contract.h") for path in dependencies):
        raise SystemExit("Native consumer did not include complete real common/native/thread headers")
    controls = {}
    for name, extra, diagnostic in (
        ("unix", ["-DUNIX=1"], "cannot select another platform"),
        ("profile", ["-UKNYTOS_SERVICE_WORKER"], "requires the service-worker C profile"),
        ("probe-record", ["-DKNYTOS_ERTS_TIME_CONTRACT_PROBE"], "requires the complete common time record"),
        ("descriptor", ["-DWANT_NONBLOCKING"], "descriptor readiness is not implemented"),
    ):
        log = work / ("reject-" + name + ".txt")
        rejected_consumer = consumer
        if name == "descriptor" and native_check_io:
            # The new explicit feature admits WANT_NONBLOCKING for native
            # source tokens. Still reject it when that feature is absent;
            # undefine after config.h rather than contradicting its definition.
            rejected_consumer = work / "reject-descriptor.c"
            rejected_consumer.write_text(contract.replace('#include "sys.h"',
                '#undef ERTS_KNYTOS_CHECK_IO\n#include "sys.h"', 1))
        with log.open("w") as stream:
            result = subprocess.run([*flags, f"-DERTS_KNYTOS_CLOCK_MAX_AGE_MS={age_ms}", *extra,
                                     "-fsyntax-only", rejected_consumer], cwd=out / "build",
                                    stdout=stream, stderr=subprocess.STDOUT)
        if result.returncode == 0 or diagnostic not in log.read_text():
            raise SystemExit("Native platform rejection failed: " + name)
        controls[name] = {"status": result.returncode, "diagnostic": diagnostic}
    bad = work / "reject-field.c"
    expected_record = "typedef struct {" + record + "} ExpectedTimeResult;"
    bad.write_text(contract.replace(expected_record, expected_record.replace(
        "ErtsMonotonicTime sys_clock_resolution;", "int sys_clock_resolution;")))
    with (work / "reject-field.txt").open("w") as log:
        result = subprocess.run([*flags, f"-DERTS_KNYTOS_CLOCK_MAX_AGE_MS={age_ms}",
                                 "-fsyntax-only", bad], cwd=out / "build",
                                stdout=log, stderr=subprocess.STDOUT)
    if result.returncode == 0 or "Native time record field mismatch" not in (work / "reject-field.txt").read_text():
        raise SystemExit("Native time record field control did not reject")
    controls["field"] = {"status": result.returncode, "diagnostic": "Native time record field mismatch"}
    members = {path.name: digest(path) for path in objects}
    result = {"schema": "knytos.erts-native-platform.v1", "make_command": command,
              "staged_outputs_sha256": staged, "archive_sha256": digest(archive),
              "members_sha256": members, "consumer_sha256": digest(consumer), "elf_sha256": digest(elf),
              "compiler_flags": flags, "include_directories": [str(path) for path in includes],
              "dependencies": dependencies, "negative_controls": controls,
              "make_version": subprocess.check_output(["make", "--version"], text=True).splitlines()[0],
              "full_emulator_qualified": False}
    if metadata:
        from platform_metadata import common_preflight
        result["generated_metadata"] = metadata
        result["common_preflight"] = common_preflight(out, tree, flags, native_time=native_time)
    if native_time:
        from platform_time import qualify_time
        result["native_time"] = qualify_time(out, tree, sdk, flags, toolchain, result)
    if native_pre_init:
        from platform_pre_init import qualify_pre_init
        result["native_pre_init"] = qualify_pre_init(out, tree, sdk, flags, toolchain, result)
    if native_internal:
        from platform_internal import qualify_internal
        result["native_internal"] = qualify_internal(out, tree, sdk, flags, toolchain, result, otp_source, otp_pin,
                                                      native_console=native_console, native_sleep=native_sleep, native_errno=native_errno)
    if native_sys_alloc:
        from platform_sys_alloc import qualify_sys_alloc
        result["native_sys_alloc"] = qualify_sys_alloc(out, tree, sdk, toolchain, result, otp_source, otp_pin,
                                                       native_alloc_fatal=native_alloc_fatal)
    if native_alcu_init:
        from platform_alcu_init import qualify_alcu_init
        result["native_alcu_init"] = qualify_alcu_init(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_utils:
        from platform_utils import qualify_utils
        result["native_utils"] = qualify_utils(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_alloc_fatal:
        from platform_alloc_fatal import qualify_alloc_fatal
        result["native_alloc_fatal"] = qualify_alloc_fatal(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_early_state:
        from platform_early_state import qualify_early_state
        result["native_early_state"] = qualify_early_state(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_unicode:
        from platform_unicode import qualify_unicode
        result["native_unicode"] = qualify_unicode(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    strategy_archives = ()
    if native_alloc_prereqs:
        from platform_alloc_prereqs import prepare_archive
        strategy_archives = (prepare_archive(out, tree, sdk),)
    if native_afit_start:
        from platform_afit_start import qualify_afit_start
        result["native_afit_start"] = qualify_afit_start(out, tree, sdk, toolchain, result, otp_source, otp_pin, strategy_archives)
    if native_poll_wake:
        from platform_poll_wake import qualify_poll_wake
        result["native_poll_wake"] = qualify_poll_wake(out, tree, sdk, toolchain, result)
    if native_block_alloc:
        from platform_block_alloc import qualify_block_alloc
        result["native_block_alloc"] = qualify_block_alloc(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_alloc_prereqs:
        from platform_alloc_prereqs import qualify_alloc_prereqs
        result["native_alloc_prereqs"] = qualify_alloc_prereqs(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_terminal_exit:
        from platform_terminal_exit import qualify_terminal_exit
        result["native_terminal_exit"] = qualify_terminal_exit(out, tree, sdk, toolchain, result)
    if native_global_alloc:
        from platform_global_alloc import qualify_global_alloc
        result["native_global_alloc"] = qualify_global_alloc(out, tree, sdk, toolchain, result, otp_source, otp_pin, native_errno=native_errno, native_safe_hash=native_safe_hash, native_pollset=native_pollset)
    if native_check_io:
        from platform_check_io import qualify_check_io
        result["native_check_io"] = qualify_check_io(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_progress_init:
        from platform_progress_init import qualify_progress_init
        result["native_progress_init"] = qualify_progress_init(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_late_startup:
        from platform_late_startup import qualify_late_startup
        result["native_late_startup"] = qualify_late_startup(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_sys_env:
        from platform_sys_env import qualify_sys_env
        result["native_sys_env"] = qualify_sys_env(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_sys_init:
        from platform_sys_init import qualify_sys_init
        result["native_sys_init"] = qualify_sys_init(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_early_init:
        from platform_early_init import qualify_early_init
        result["native_early_init"] = qualify_early_init(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_time_core:
        from platform_time_core import qualify_time_core
        result["native_time_core"] = qualify_time_core(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_vm_foundation:
        from platform_vm_foundation import qualify_vm_foundation
        result["native_vm_foundation"] = qualify_vm_foundation(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_process_core:
        from platform_process_core import qualify_process_core
        result["native_process_core"] = qualify_process_core(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_scheduler_layout:
        from platform_scheduler_layout import qualify_scheduler_layout
        result["native_scheduler_layout"] = qualify_scheduler_layout(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_post_scheduler:
        from platform_post_scheduler import qualify_post_scheduler
        result["native_post_scheduler"] = qualify_post_scheduler(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_code_foundation:
        from platform_code_foundation import qualify_code_foundation
        result["native_code_foundation"] = qualify_code_foundation(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_atom_core:
        from platform_atom_core import qualify_atom_core
        result["native_atom_core"] = qualify_atom_core(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_table_core:
        from platform_table_core import qualify_table_core
        result["native_table_core"] = qualify_table_core(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_bif_core:
        from platform_bif_core import qualify_bif_core
        result["native_bif_core"] = qualify_bif_core(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_term_core:
        from platform_term_core import qualify_term_core
        result["native_term_core"] = qualify_term_core(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_code_storage:
        from platform_code_storage import qualify_code_storage
        result["native_code_storage"] = qualify_code_storage(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_value_copy:
        from platform_value_copy import qualify_value_copy
        result["native_value_copy"] = qualify_value_copy(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_io_queue:
        from platform_io_queue import qualify_io_queue
        result["native_io_queue"] = qualify_io_queue(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_trace_metadata:
        from platform_trace_metadata import qualify_trace_metadata
        result["native_trace_metadata"] = qualify_trace_metadata(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_process_values:
        from platform_process_values import qualify_process_values
        result["native_process_values"] = qualify_process_values(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_tuple_bifs:
        from platform_tuple_bifs import qualify_tuple_bifs
        result["native_tuple_bifs"] = qualify_tuple_bifs(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_iolist:
        from platform_iolist import qualify_iolist
        result["native_iolist"] = qualify_iolist(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_literal_scan:
        from platform_literal_scan import qualify_literal_scan
        result["native_literal_scan"] = qualify_literal_scan(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_code_lifecycle:
        from platform_code_lifecycle import qualify_code_lifecycle
        result["native_code_lifecycle"] = qualify_code_lifecycle(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_nfunc:
        from platform_nfunc import qualify_nfunc
        result["native_nfunc"] = qualify_nfunc(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_guard_dispatch:
        from platform_guard_dispatch import qualify_guard_dispatch
        result["native_guard_dispatch"] = qualify_guard_dispatch(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_env_bifs:
        from platform_env_bifs import qualify_env_bifs
        result["native_env_bifs"] = qualify_env_bifs(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    if native_math_bifs:
        from platform_math_bifs import qualify_math_bifs
        result["native_math_bifs"] = qualify_math_bifs(out, tree, sdk, toolchain, result, otp_source, otp_pin)
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
