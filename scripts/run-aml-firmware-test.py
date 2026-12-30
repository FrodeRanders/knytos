#!/usr/bin/env python3
"""Qualify copied QEMU firmware under the hardware-denied host AML profile.

This produces observations and expected rejections. It grants no PCI/MMIO/IRQ
resource and does not run namespace initialization or select an interrupt mode.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("probe", ROOT / "scripts/run-aml-probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def inputs(capture, output):
    with (capture / "manifest.json").open("rb") as stream:
        raw = stream.read(256 * 1024 + 1)
    probe.require(len(raw) <= 256 * 1024, "capture manifest size")
    manifest = json.loads(raw)
    probe.require(manifest["format"] == "KNYTOS_ACPI_CAPTURE" and
                  manifest["arch"] in ("aarch64", "x86_64"), "capture profile")
    records = manifest["tables"]
    probe.require(1 <= len(records) <= 256, "capture table count")
    paths = []
    for i, record in enumerate(records):
        name = "dsdt.aml" if i == 0 else f"ssdt-{i-1:03}.aml"
        probe.require(record["index"] == i and record["file"] == name and
                      record["signature"] == ("DSDT" if i == 0 else "SSDT") and
                      re.fullmatch("[0-9a-f]{64}", record["sha256"]), "capture table identity")
        paths.append(capture / name)
    snapshots, identities = probe.snapshot_inputs(paths, output)
    for i, path in enumerate(snapshots):
        body = path.read_bytes()
        probe.require(len(body) == records[i]["length"] and
                      hashlib.sha256(body).hexdigest() == records[i]["sha256"], "capture bytes changed")
    return manifest, snapshots, identities


def cases(arch):
    # The raw _PRT is observed in the firmware's default mode. No _PIC call,
    # inferred GSI, link programming or hierarchical device admission occurs.
    result = [("pci-hid", "\\_SB.PCI0._HID", "value"),
              ("pci-cid", "\\_SB.PCI0._CID", "value"),
              ("pci-uid", "\\_SB.PCI0._UID", "zero"),
              ("pci-segment", "\\_SB.PCI0._SEG", "zero" if arch == "aarch64" else "not-found"),
              ("pci-bus", "\\_SB.PCI0._BBN", "zero" if arch == "aarch64" else "not-found"),
              ("pci-resources", "\\_SB.PCI0._CRS", "buffer"),
              ("pci-routing", "\\_SB.PCI0._PRT", "routes" if arch == "aarch64" else "allocation-limit")]
    if arch == "aarch64":
        result += [(f"link-{i}", f"\\_SB.L00{i}._CRS", "buffer") for i in range(4)]
    else:
        result += [("link-resources", "\\_SB.LNKA._CRS", "pci-access"),
                   ("link-status", "\\_SB.LNKA._STA", "pci-access"),
                   ("hpet-status", "\\_SB.HPET._STA", "memory-access")]
    return result


def validate(result, expectation):
    observation = result.get("observation", {})
    if expectation in ("not-found", "pci-access", "memory-access", "allocation-limit"):
        probe.require(observation.get("accepted") is False and
                      observation.get("reason") == expectation and
                      "kind" not in observation, result)
        if expectation == "not-found":
            probe.require(observation.get("status") == 6, result)
        if expectation == "allocation-limit":
            probe.require(observation.get("peak_allocations") == 4096 and observation["allocations"] < 100000, result)
        return
    probe.require(observation.get("accepted") and observation["retained_bytes"] == 0 and
                  observation["denied_accesses"] == 0, result)
    if expectation == "zero":
        probe.require(observation.get("integer") == 0, result)
    elif expectation == "value":
        probe.require(observation.get("kind") in (1, 2), result)
    elif expectation == "buffer":
        probe.require(observation.get("kind") == 3 and bytes.fromhex(observation["hex"]), result)
    elif expectation == "routes":
        rows = observation.get("package", [])
        probe.require(observation.get("kind") == 4 and len(rows) == 128, result)
        for row in rows:
            entries = row.get("package", [])
            probe.require(len(entries) == 4 and entries[0].get("kind") == 1 and
                          entries[1].get("integer") in range(4) and entries[2].get("kind") == 2 and
                          entries[2].get("namepath") is True and entries[3].get("integer") == 0, row)
    else:
        raise ValueError("unsupported expectation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, action="append", required=True)
    parser.add_argument("--source", type=Path, default=ROOT / ".dependencies/uacpi-evaluation")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {"passed": False, "scope": "native-captured tables with host-only hardware-denied AML; x86 routing budget rejection remains open; no resource admission or native interpreter"}
    try:
        result["sources_sha256"] = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                                    for p in [Path(__file__).resolve(), ROOT / "scripts/extract-acpi-capture.py",
                                              ROOT / "scripts/run-aml-probe.py", *sorted(probe.PROBE.rglob("*"))] if p.is_file()}
        result["clang"] = subprocess.check_output(["clang", "--version"], text=True)
        result["pin"] = probe.materialize(args.source, output / "engine")
        binary = output / "probe"
        probe.build(output / "engine", binary, output / "build.log", patched=True)
        result["binary_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
        result["profiles"] = []
        for i, capture in enumerate(args.capture):
            directory = output / f"profile-{i}"
            directory.mkdir(mode=0o700)
            manifest, snapshots, identities = inputs(capture, directory)
            profile = {"capture": manifest, "inputs": identities, "routing_observed": manifest["arch"] == "aarch64",
                       "routing_admitted": False, "results": []}
            result["profiles"].append(profile)
            for name, method, expectation in cases(manifest["arch"]):
                observed = probe.evaluate(binary, snapshots[0], method, directory / f"{name}.log",
                                          ssdts=snapshots[1:])
                observed.update(case=name, expectation=expectation)
                profile["results"].append(observed)
                (output / "observations.json").write_text(json.dumps(result, indent=2) + "\n")
                validate(observed, expectation)
        result["passed"] = True
    finally:
        (output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f'Passed {sum(len(p["results"]) for p in result["profiles"])} firmware observations')


if __name__ == "__main__":
    main()
