#!/usr/bin/env python3
"""Qualify the freestanding restricted AML callbacks; no native boot or launch."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "tools/aml-native"
spec = importlib.util.spec_from_file_location("core", ROOT / "scripts/build-aml-freestanding.py")
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
probe = core.probe

CASES = ["allocator", "allocator-churn", "allocator-capacity", "before-begin", "sync", "views", "config-overlap",
         "config-virtual-overlap", "config-overflow", "config-rsdp", "config-limit", "config-clock",
         "live-limit", "total-limit", "heap-limit", "size-overflow", "double-free", "foreign-free", "wrong-kind",
         "deadline", "dispatch-limit", "clock-overflow", "clock-start-failure", "clock-reentrant",
         "clock-backwards", "clock-failure", "map-closed", "map-crossing", "map-overflow", "unmap-foreign",
         "unmap-size", "map-limit", "would-block", "semaphore-overflow", "recursive-spin", "irq-order",
         "held-spin-free", "mmio", "pci", "io", "irq", "async", "sleep", "firmware", "failure-retention", "incomplete", "begin-twice"]
ENGINE = {"\\MAIN": "ok", "\\_SB.TPM0._CRS": "ok", "\\LOOP": "dispatch",
          "\\RECU": "engine", "\\HUGE": "heap", "\\READ": "input", "\\WRIT": "input",
          "\\IOPR": "hardware", "\\PCI0.DEV0.PCIR": "hardware", "\\SLEP": "wait",
          "\\STAL": "wait", "\\NOTF": "opcode", "\\DREG": "opcode", "\\BLDR": "opcode",
          "\\UNLD": "opcode", "\\EWT0": "wait", "\\DLOD": "opcode", "\\ALIA": "input"}


def execute(binary, arguments, directory, *, control=False):
    command = [str(binary), *map(str, arguments)]
    # Each test owns a fresh process/image. Its terminal retained state has no
    # external grant. ASan/UBSan remain active; no per-case deadline is extended.
    with (directory / "stderr.txt").open("wb") as stream:
        child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=stream,
                                 start_new_session=True, env=dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=1"))
        try:
            stdout, _ = child.communicate(timeout=3)
        finally:
            probe.stop_worker(child)
            child.stdout.close()
    (directory / "stdout.txt").write_bytes(stdout)
    if control:
        diagnostic = (directory / "stderr.txt").read_text()
        probe.require(child.returncode == -signal.SIGABRT and "check failed:" in diagnostic and
                      "ERROR: AddressSanitizer" not in diagnostic and "runtime error:" not in diagnostic,
                      (arguments, child.returncode, "control must fail its policy assertion"))
        return {"command": command, "exit_code": child.returncode, "outcome": "policy-assertion-rejected"}
    probe.require(child.returncode == 0, (arguments, child.returncode))
    return {"command": command, "exit_code": child.returncode, "observation": json.loads(stdout)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".dependencies/uacpi-evaluation")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--llvm-bin", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {"passed": False, "scope": "sanitized host execution and two-target callback link audit; no native launch, custody or retirement qualification", "cross": [], "tests": [], "controls": []}
    try:
        inputs = [Path(__file__).resolve(), ROOT / "scripts/build-aml-freestanding.py", ROOT / "scripts/run-aml-probe.py",
                  *sorted(ADAPTER.glob("*.c")), ADAPTER / "adapter.h", ADAPTER / "imports.json",
                  probe.PROBE / "checkpoint.h", probe.PROBE / "engine.patch", probe.PROBE / "source.lock",
                  probe.PROBE / "fixtures/discovery.asl"]
        result["sources_sha256"] = {str(p.relative_to(ROOT)): core.sha(p) for p in inputs}
        command = ["python3", "-B", ROOT / "scripts/build-aml-freestanding.py", "--source", args.source.resolve(),
                   "--output", output / "core", "--llvm-bin", args.llvm_bin.resolve()]
        probe.run(command, output / "core-build.txt", timeout=120)
        baseline = json.loads((output / "core/results.json").read_text())
        probe.require(baseline["passed"], "core build")
        result["core_manifest_sha256"] = core.sha(output / "core/results.json")
        result["pin"] = baseline["pin"]
        result["versions"] = baseline["versions"]
        engine = output / "core/engine"
        policy = json.loads((ADAPTER / "imports.json").read_text())
        required = {name for names in policy["required_imports"].values() for name in names}
        readobj = args.llvm_bin.resolve() / "llvm-readobj"
        lld = core.linker()
        for profile in baseline["profiles"]:
            directory = output / profile["arch"]
            directory.mkdir()
            original = profile["commands"][0]
            flags = original[1:original.index("-MD")]
            obj = directory / "adapter.o"
            dep = directory / "adapter.d"
            compile_command = [original[0], *flags, "-MD", "-MF", dep, "-MT", "adapter", "-c", ADAPTER / "adapter.c", "-o", obj]
            probe.run(compile_command, directory / "build.txt")
            deps = core.dependencies(dep, ADAPTER / "adapter.c", engine, Path(baseline["compiler_headers"]))
            # Only the reviewed adapter header extends the core's header closure.
            for h in deps:
                if Path(h["path"]) == ADAPTER / "adapter.h": h["kind"] = "adapter-interface"
            probe.require(not any(h["kind"] == "unapproved" for h in deps), deps)
            linked = directory / "worker-core.o"
            link_command = [lld, "-flavor", "gnu", "-r", output / "core" / profile["arch"] / "uacpi-core.o", obj, "-o", linked]
            probe.run(link_command, directory / "link.txt")
            meta = core.inspect(linked, readobj, directory / "object.json")
            adapter_meta = core.inspect(obj, readobj, directory / "adapter-object.json")
            probe.require(required <= set(adapter_meta["exports"]), "missing adapter callbacks")
            frames = core.stack_usage([obj.with_suffix(".su")])
            linked_policy = {**policy, "required_imports": {},
                             "required_exports": policy["required_exports"] + sorted(required) +
                             ["knytos_aml_adapter_begin", "knytos_aml_adapter_seal_inputs",
                              "knytos_aml_adapter_finish", "knytos_aml_adapter_stats"]}
            rejection = core.audit(meta, profile["stack_frames"] + frames,
                                   core.TARGETS[profile["arch"]][1], linked_policy, deps)
            probe.require(frames and rejection is None, (profile["arch"], rejection))
            record = {"arch": profile["arch"], "compile_command": list(map(str, compile_command)),
                      "link_command": list(map(str, link_command)), "adapter_sha256": core.sha(obj),
                      "linked_sha256": core.sha(linked), "headers": deps, "imports": meta["imports"],
                      "resolved_callbacks": len(required), "stack_frames": frames,
                      "writable_static_bytes": sum(s["size"] for s in adapter_meta["sections"] if s["flags"] & 3 == 3)}
            result["cross"].append(record)
        binary = output / "adapter-test"
        host_command = ["clang", "-std=c17", "-D_POSIX_C_SOURCE=200809L", "-DUACPI_REDUCED_HARDWARE",
                        "-DUACPI_NATIVE_MMIO", "-DUACPI_USE_BUILTIN_STRING", "-DUACPI_DEFAULT_MAX_CALL_STACK_DEPTH=16",
                        "-DUACPI_DEFAULT_LOOP_TIMEOUT_SECONDS=1", "-include", probe.PROBE / "checkpoint.h",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer",
                        "-g", "-O1", "-Wall", "-Wextra", "-Werror", "-I", engine / "include",
                        ADAPTER / "adapter.c", ADAPTER / "test-adapter.c", *sorted((engine / "source").glob("*.c")), "-o", binary]
        result["host_compile_command"] = list(map(str, host_command))
        probe.run(host_command, output / "host-build.txt", timeout=120)
        result["binary_sha256"] = core.sha(binary)
        probe.run(["iasl", "-p", output / "discovery", probe.PROBE / "fixtures/discovery.asl"], output / "iasl.txt")
        result["fixture_sha256"] = core.sha(output / "discovery.aml")
        for i, arguments in enumerate([[case] for case in CASES] + [["engine:" + method, output / "discovery.aml", expected] for method, expected in ENGINE.items()]):
            directory = output / f"test-{i:03}"
            directory.mkdir()
            result["tests"].append(execute(binary, arguments, directory))
        mutations = [
            ("closed-map", "map-closed", "owner.phase != TABLES || !within_budget() || !length", "!within_budget() || !length"),
            ("overwrite-failure", "live-limit", "if (owner.stats.failure == KNYTOS_AML_OK) owner.stats.failure = reason;", "owner.stats.failure = reason;"),
            ("free-after-failure", "failure-retention", "if (!memory || !active()) return;", "if (!memory) return;"),
            ("ignore-deadline", "deadline", "if (now >= owner.deadline) fail(KNYTOS_AML_DEADLINE);", "(void)now;"),
            ("ignore-heap-limit", "heap-limit", "if (offset > owner.heap_limit || size > owner.heap_limit - offset)", "if (false)"),
        ]
        source = (ADAPTER / "adapter.c").read_text()
        # Compile engine + harness once as an archive for control variants. Each
        # mutation changes only the adapter, with no external hardware code.
        archive = output / "host-common.a"
        objects = []
        fixed_flags = host_command[1:host_command.index(ADAPTER / "adapter.c")]
        for i, cfile in enumerate([ADAPTER / "test-adapter.c", *sorted((engine / "source").glob("*.c"))]):
            obj = output / f"host-common-{i:02}.o"
            probe.run(["clang", *fixed_flags, "-c", cfile, "-o", obj], output / "host-common-build.txt")
            objects.append(obj)
        probe.run([args.llvm_bin.resolve() / "llvm-ar", "rcsD", archive, *objects], output / "host-common-archive.txt")
        result["control_common_archive_sha256"] = core.sha(archive)
        result["control_common_objects_sha256"] = {obj.name: core.sha(obj) for obj in objects}
        for name, case, old, new in mutations:
            probe.require(source.count(old) == 1, (name, "mutation target"))
            directory = output / f"control-{name}"
            directory.mkdir()
            mutated = directory / "adapter.c"
            mutated.write_text(source.replace(old, new))
            binary_control = directory / "adapter-test"
            command = ["clang", *fixed_flags, "-I", ADAPTER, mutated, archive, "-o", binary_control]
            probe.run(command, directory / "build.txt", timeout=120)
            observation = execute(binary_control, [case], directory, control=True)
            result["controls"].append({"case": name, "source_sha256": core.sha(mutated),
                                       "binary_sha256": core.sha(binary_control), "compile_command": list(map(str, command)), **observation})
        probe.require(all(core.sha(ROOT / path) == digest for path, digest in result["sources_sha256"].items()), "inputs changed during qualification")
        for relative, digest in baseline["profiles"][0]["inputs_sha256"].items():
            probe.require(core.sha(engine / relative) == digest, (relative, "materialized engine changed during qualification"))
        result["passed"] = True
    finally:
        (output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f'AML adapter: {len(result["cross"])} target links, {len(result["tests"])} sanitized host cases and {len(result["controls"])} controls passed; native launch remains gated')


if __name__ == "__main__":
    main()
