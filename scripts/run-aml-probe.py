#!/usr/bin/env python3
"""Build and qualify the pinned host-only AML candidate without hardware access.

Reads a local Git object at the exact pin, independently of checkout changes.
No network, kernel dependency or device grant is created by this command.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import tarfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tools/aml-probe"


def require(condition, detail):
    if not condition:
        raise RuntimeError(f"AML qualification failed: {detail}")


def stop_worker(child):
    if child.poll() is None:
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            child.wait(timeout=1)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait(timeout=10)


def run(command, log, *, cwd=ROOT, timeout=60):
    with log.open("ab") as stream:
        child = subprocess.Popen([str(x) for x in command], cwd=cwd, stdout=stream,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        try:
            status = child.wait(timeout=timeout)
            if status:
                raise subprocess.CalledProcessError(status, command)
        finally:
            stop_worker(child)


def materialize(source, output):
    pin = tomllib.loads((PROBE / "source.lock").read_text())
    archive = subprocess.check_output(
        ["git", "-C", str(source), "archive", "--format=tar", pin["revision"]], timeout=30)
    if len(archive) > 8 * 1024 * 1024 or hashlib.sha256(archive).hexdigest() != pin["archive_sha256"]:
        raise ValueError("uACPI archive differs from the reviewed pin")
    output.mkdir()
    with tarfile.open(fileobj=io.BytesIO(archive)) as entries:
        for entry in entries:
            name = Path(entry.name)
            if name.is_absolute() or ".." in name.parts or not (entry.isfile() or entry.isdir()):
                raise ValueError("unsupported source archive member")
            target = output / name
            if entry.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(entries.extractfile(entry).read())
    return pin


def build(source, binary, log, *, patched, adapter=PROBE):
    if patched:
        run(["patch", "--batch", "-p1", "-i", PROBE / "engine.patch"], log, cwd=source)
    command = ["clang", "-std=c17", "-D_POSIX_C_SOURCE=200809L", "-DUACPI_REDUCED_HARDWARE",
               "-DUACPI_NATIVE_MMIO", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
               "-fno-omit-frame-pointer", "-g", "-O1", "-Wall", "-Wextra", "-Werror",
               "-include", adapter / "checkpoint.h", "-I", source / "include",
               adapter / "probe.c", *sorted((source / "source").glob("*.c")), "-o", binary]
    run(command, log, timeout=120)


def evaluate(binary, dsdt, method, log, *, ssdts=(), steps=100000, heap=4*1024*1024,
             deadline_ms=250, depth=16, clock="real", timeout=3, namespace=False):
    query = "@namespace:" + method if namespace else method
    command = [str(x) for x in [binary, query, steps, heap, deadline_ms, depth, clock, dsdt, *ssdts]]
    # Terminal retention is deliberate in rejected workers. ASan/UBSan remain
    # enabled; a leak-only report is not a physical-release proof. Successful
    # workers independently require the adapter's actual live-byte/count zero.
    environment = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=1")
    with log.open("wb") as stream:
        child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=stream,
                                 start_new_session=True, env=environment)
        try:
            stdout, _ = child.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"command": command, "outcome": "worker-timeout"}
        finally:
            stop_worker(child)
            child.stdout.close()
    log.with_suffix(".stdout").write_bytes(stdout)

    result = {"command": command, "exit_code": child.returncode}
    if child.returncode not in (0, 1):
        raise RuntimeError(f"probe worker exited {child.returncode}: {stdout[:4096]!r}")
    result["observation"] = json.loads(stdout)
    if result["observation"]["accepted"] != (child.returncode == 0):
        raise RuntimeError(f"probe worker failed: {result}")
    return result


def snapshot_inputs(paths, output):
    require(1 <= len(paths) <= 256, "input table count")
    snapshots, identities = [], {}
    total = 0
    for index, source in enumerate(paths):
        with source.open("rb") as stream:
            data = stream.read(65537)
        require(36 <= len(data) <= 65536, "input table size")
        total += len(data)
        require(total <= 1024 * 1024, "aggregate input bytes")
        target = output / f"input-{index:03}.aml"
        target.write_bytes(data)
        target.chmod(0o400)
        snapshots.append(target)
        identities[target.name] = {"source": str(source.resolve()),
                                   "sha256": hashlib.sha256(data).hexdigest()}
    return snapshots, identities


def fixtures(output):
    for source in sorted((PROBE / "fixtures").glob("*.asl")):
        run(["iasl", "-p", output / source.stem, source], output / "iasl.log")
    # A complete checksum-valid SDT with malformed AML after an earlier name.
    # This tests rejection of a usable prefix, not header/checksum rejection.
    data = bytearray((output / "discovery.aml").read_bytes()[:36])
    data.extend(b"\x08GOOD\x0a\x2a\xfe")  # Name(GOOD, 42), invalid opcode
    data[4:8] = len(data).to_bytes(4, "little")
    data[9] = 0
    data[9] = -sum(data) & 255
    (output / "malformed.aml").write_bytes(data)
    data[:4] = b"SSDT"
    data[9] = 0
    data[9] = -sum(data) & 255
    (output / "malformed-ssdt.aml").write_bytes(data)
    for name, expression in (
        ("package-depth", "Package () { " * 9 + "One" + " }" * 9),
        ("package-nodes", "Package () { " + ", ".join(["Package () { " + ", ".join(["One"] * 64) + " }"] * 16) + " }")
    ):
        source = output / (name + ".asl")
        source.write_text('DefinitionBlock ("", "DSDT", 2, "KNYTOS", "PKGLIMIT", 1) { Method (MAIN, 0) { Return (' + expression + ') } }\n')
        run(["iasl", "-p", output / name, source], output / "iasl.log")
    bad = bytearray((output / "discovery.aml").read_bytes())
    bad[9] ^= 1
    (output / "bad-checksum.aml").write_bytes(bad)


def campaign(binary, output):
    dsdt = output / "discovery.aml"
    results = []

    def case(name, method, expected=None, reason=None, **options):
        source = options.pop("dsdt", dsdt)
        result = evaluate(binary, source, method, output / f"{name}.log", **options)
        result["case"] = name
        results.append(result)
        (output / "observations.json").write_text(json.dumps(results, indent=2) + "\n")
        observed = result.get("observation", {})
        if reason:
            require(not observed.get("accepted", True) and observed.get("reason") == reason, (name, result))
            require("kind" not in observed and "integer" not in observed and "hex" not in observed, (name, result))
        else:
            require(observed.get("accepted") and observed["retained_bytes"] == 0, (name, result))
            if isinstance(expected, int):
                require(observed.get("integer") == expected, (name, result))
            elif isinstance(expected, bytes):
                require(bytes.fromhex(observed.get("hex", "")) == expected, (name, result))
        return observed

    case("constant", "\\MAIN", 42)
    case("empty-buffer", "\\EMPT", b"")
    package = case("package", "\\PACK")
    require(package["package"][0]["integer"] == 42 and
            bytes.fromhex(package["package"][1]["hex"]) == b"abc\0" and
            package["package"][1]["namepath"] is False and
            bytes.fromhex(package["package"][2]["hex"]) == b"\x01\x02" and
            package["package"][3]["package"][0]["integer"] == 0, package)
    case("package-shared-bytes", "\\PBYT", reason="result-limit")
    case("package-depth", "\\MAIN", reason="result-limit", dsdt=output / "package-depth.aml")
    case("package-nodes", "\\MAIN", reason="result-limit", dsdt=output / "package-nodes.aml")
    case("os-identity", "\\_OS", b"Knytos AML probe\0")
    case("hid", "\\_SB.TPM0._HID", b"MSFT0101\0")
    case("status", "\\_SB.TPM0._STA", 15)
    resources = case("resources", "\\_SB.TPM0._CRS")
    require(bytes.fromhex(resources["hex"]) == bytes.fromhex("860900010000d4fe0050000089060005012a0000007900"), resources)
    case("no-implicit-ini", "\\INI0", 0)
    case("no-implicit-reg", "\\REG0", 0)
    case("ssdt-order", "\\ORDR", 12, ssdts=[output / "first.aml", output / "second.aml"])
    case("ssdt-reverse", "\\ORDR", 21, ssdts=[output / "second.aml", output / "first.aml"])
    case("loop", "\\LOOP", reason="dispatch-limit", steps=10000, clock="frozen")
    case("table-load-loop", "\\GOOD", reason="dispatch-limit", steps=10000,
         clock="frozen", dsdt=output / "load-loop.aml")
    case("shared-dispatch-budget", "\\MAIN", reason="dispatch-limit", steps=1)
    case("deadline", "\\LOOP", reason="deadline", steps=10000000, deadline_ms=1)
    case("recursion", "\\RECU", reason="call-depth")
    case("large-allocation", "\\HUGE", reason="heap-limit")
    case("startup-allocation", "\\MAIN", reason="heap-limit", heap=1)
    case("memory-read", "\\READ", reason="memory-access")
    case("memory-write", "\\WRIT", reason="memory-access")
    case("table-address-alias", "\\ALIA", reason="memory-access")
    case("port-read", "\\IOPR", reason="io-access")
    case("pci-read", "\\PCI0.DEV0.PCIR", reason="pci-access")
    case("sleep", "\\SLEP", reason="sleep-denied")
    case("stall", "\\STAL", reason="stall-denied")
    case("dynamic-table", "\\DLOD", reason="dynamic-table")
    case("existing-table-load", "\\DLOD", reason="dynamic-table", ssdts=[output / "first.aml"])
    case("buffer-table-load", "\\BLDR", reason="dynamic-table")
    case("table-unload", "\\UNLD", reason="dynamic-table")
    case("data-table-region", "\\DREG", reason="table-region")
    case("notify", "\\NOTF", reason="notify-denied")
    case("event-wait", "\\EWT0", reason="wait-denied")
    case("missing-method", "\\NOEX", reason="not-found")
    case("osi-absent", "\\_OSI", reason="not-found")
    case("malformed-aml", "\\GOOD", reason="engine-error", dsdt=output / "malformed.aml")
    case("malformed-ssdt", "\\MAIN", reason="engine-error", ssdts=[output / "malformed-ssdt.aml"])
    case("nested-module-error", "\\GOOD", reason="engine-error", dsdt=output / "nested-error.aml")
    case("bad-checksum", "\\MAIN", reason="input", dsdt=output / "bad-checksum.aml")
    case("table-count", "\\MAIN", reason="input", ssdts=[output / "first.aml"] * 256)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".dependencies/uacpi-evaluation")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--controls", action="store_true", help="also require the unpatched engine to fail the admission controls")
    parser.add_argument("--dsdt", type=Path, help="evaluate this captured DSDT instead of running the synthetic campaign")
    parser.add_argument("--ssdt", type=Path, action="append", default=[])
    parser.add_argument("--method", default="\\MAIN")
    parser.add_argument("--namespace", action="store_true", help="resolve _PRT links and copy static namespace attributes in the same worker")
    args = parser.parse_args()
    if args.dsdt and args.controls:
        parser.error("--controls applies to the built-in campaign")
    if not args.dsdt and (args.ssdt or args.method != "\\MAIN"):
        parser.error("--ssdt and --method require --dsdt")
    if args.namespace and not args.dsdt:
        parser.error("--namespace requires --dsdt and an explicit _PRT --method")
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {"passed": False, "scope": "host-only AML candidate; synthetic reduced FADT; no device admission, native execution or production custody"}
    try:
        supplied = None
        if args.dsdt:
            supplied, identities = snapshot_inputs([args.dsdt, *args.ssdt], output)
            result["input_snapshots"] = identities
        result["pin"] = materialize(args.source, output / "engine")
        result["source_sha256"] = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in [Path(__file__).resolve(), ROOT / "scripts/tests/test-aml-probe.py",
                                             ROOT / "scripts/run-host-tests.sh", *sorted(PROBE.rglob("*"))] if p.is_file()}
        result["clang"] = subprocess.check_output(["clang", "--version"], text=True)
        result["iasl"] = subprocess.check_output(["iasl", "-v"], text=True)
        binary = output / "probe"
        build(output / "engine", binary, output / "build.log", patched=True)
        if args.dsdt:
            result["results"] = [evaluate(binary, supplied[0], args.method,
                                         output / "query.log", ssdts=supplied[1:], namespace=args.namespace)]
            result["passed"] = result["results"][0].get("observation", {}).get("accepted", False)
        else:
            fixtures(output)
            result["results"] = campaign(binary, output)
            if args.controls:
                materialize(args.source, output / "unpatched")
                # Keep the host identity/disabled-OSI cleanup fix, but restore
                # stock dispatch, opcode and namespace-error behavior.
                shutil.copyfile(output / "engine/source/namespace.c", output / "unpatched/source/namespace.c")
                build(output / "unpatched", output / "unpatched-probe", output / "control-build.log", patched=False)
                step = evaluate(output / "unpatched-probe", output / "discovery.aml", "\\MAIN",
                                output / "control-step.log", steps=1)
                require(step.get("observation", {}).get("integer") == 42, step)
                loop = evaluate(output / "unpatched-probe", output / "discovery.aml", "\\LOOP",
                                output / "control-loop.log", clock="frozen")
                require(loop.get("observation", {}).get("reason") in ("allocation-limit", "deadline") and
                        loop["observation"]["dispatches"] == 0, loop)
                prefix = evaluate(output / "unpatched-probe", output / "malformed.aml", "\\GOOD",
                                  output / "control-prefix.log")
                require(prefix.get("observation", {}).get("integer") == 42, prefix)
                materialize(args.source, output / "osi-control")
                run(["patch", "--batch", "-p1", "-i", PROBE / "engine.patch"],
                    output / "osi-control-build.log", cwd=output / "osi-control")
                namespace = output / "osi-control/source/namespace.c"
                namespace.write_text((output / "unpatched/source/namespace.c").read_text().replace(
                    "        /* Disabled _OSI must not leave an unattached owning object. */\n"
                    "        if (ns == UACPI_PREDEFINED_NAMESPACE_OSI &&\n"
                    "            uacpi_check_flag(UACPI_FLAG_NO_OSI))\n"
                    "            continue;\n\n", ""))
                build(output / "osi-control", output / "osi-control-probe",
                      output / "osi-control-build.log", patched=False)
                osi = evaluate(output / "osi-control-probe", output / "discovery.aml", "\\MAIN",
                               output / "control-osi.log")
                require(osi.get("observation", {}).get("reason") == "cleanup-incomplete" and
                        osi["observation"]["retained_bytes"] == 144, osi)
                late = evaluate(output / "unpatched-probe", output / "discovery.aml", "\\MAIN",
                                output / "control-late.log", ssdts=[output / "malformed-ssdt.aml"])
                require(late.get("observation", {}).get("integer") == 42, late)
                nested = evaluate(output / "unpatched-probe", output / "nested-error.aml", "\\GOOD",
                                  output / "control-nested.log")
                require(nested.get("observation", {}).get("integer") == 42, nested)
                result["controls"] = [step, loop, prefix, late, nested, osi]
            result["passed"] = True
        result["inputs_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in sorted(output.glob("*.aml"))}
        result["engine_sources_sha256"] = {
            str(p.relative_to(output / "engine")): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((output / "engine").rglob("*")) if p.is_file()}
        result["binary_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
    except BaseException as error:
        result["passed"] = False
        result["failure"] = type(error).__name__
        raise
    finally:
        (output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"AML probe passed={result['passed']}; evidence in {output}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
