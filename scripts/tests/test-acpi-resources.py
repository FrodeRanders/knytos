#!/usr/bin/env python3
"""Test the no-allocation Rust resource parser, including captured AML results.

The seven firmware buffers are already published observations from successful
native captures. This check parses those bytes; it does not execute AML again
or qualify native namespace/driver admission.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "crates/catten/src/environment/acpi/resources.rs"
FIRMWARE = ROOT / "docs/reports/audits/evidence/2026-12-30-aml-firmware/firmware/results.json"
channel = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
rustc = subprocess.check_output(["rustup", "which", "--toolchain", channel, "rustc"], text=True).strip()


def firmware_tests():
    fixtures = json.loads(FIRMWARE.read_text())
    assert fixtures["passed"] is True
    cases = []
    for profile_index, profile in enumerate(fixtures["profiles"]):
        arch = profile["capture"]["arch"]
        for result in profile["results"]:
            name = result["case"]
            if name != "pci-resources" and not (arch == "aarch64" and name.startswith("link-")):
                continue
            observation = result["observation"]
            assert observation["accepted"] and observation["kind"] == 3
            body = bytes.fromhex(observation["hex"])
            values = ",".join(str(byte) for byte in body)
            if name == "pci-resources":
                counts = (4, 2, 1, 1) if arch == "aarch64" else (8, 4, 3, 1)
                check = f'''assert_eq!(parsed.len(), {counts[0]});
let memory = parsed.iter().filter(|r| matches!(r, Resource::Address(Address {{ kind: AddressKind::Memory {{ .. }}, .. }}))).count();
let io = parsed.iter().filter(|r| matches!(r, Resource::Address(Address {{ kind: AddressKind::Io, .. }}))).count();
let bus = parsed.iter().filter(|r| matches!(r, Resource::Address(Address {{ kind: AddressKind::Bus, .. }}))).count();
assert_eq!((memory, io, bus), ({counts[1]}, {counts[2]}, {counts[3]}));'''
                if arch == "aarch64":
                    check += '''
assert!(parsed.iter().any(|r| matches!(r, Resource::Address(Address {
    kind: AddressKind::Io, translation: 0x3eff0000,
    translated: Span { base: 0x3eff0000, length: 0x10000 }, .. }))));'''
            else:
                number = 35 + int(name.removeprefix("link-"))
                check = f'''assert_eq!(parsed.len(), 1);
assert_eq!(parsed.iter().next(), Some(&Resource::Interrupt(Interrupt {{
    number: InterruptNumber::Global({number}), trigger: Trigger::Level,
    polarity: Polarity::High, shared: false, wake_capable: false,
}})));'''
            test_name = f"firmware_{profile_index}_{name.replace('-', '_')}"
            # Every captured buffer must reject every incomplete prefix too.
            cases.append(f'''#[test] fn {test_name}() {{
let bytes: &[u8] = &[{values}];
let parsed = parse(bytes).unwrap();
{check}
for end in 0..bytes.len() {{ assert!(parse(&bytes[..end]).is_err()); }}
}}''')
            print(f"fixture {arch}/{name}: {len(body)} bytes sha256={hashlib.sha256(body).hexdigest()}", flush=True)
    assert len(cases) == 7
    return "\n".join(cases)


with tempfile.TemporaryDirectory(prefix="knytos-acpi-resources-") as temporary:
    source = Path(temporary) / "resources.rs"
    source.write_text(f'''#[path = "{SOURCE}"] pub mod resources;
use resources::*;
{firmware_tests()}
''')
    binary = Path(temporary) / "resources"
    subprocess.run([rustc, "--edition=2024", "--test", "-D", "warnings", "-C", "overflow-checks=yes",
                    str(source), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, timeout=15)
    # Unsafe controls must be caught through the actual parser's public API.
    controls = [
        ("skip-unsupported", "resources.rs",
         "let resource = decode::descriptor(tag, payload).map_err(error)?;",
         "let Ok(resource) = decode::descriptor(tag, payload) else { continue };",
         "resources::tests::every_unknown_tag_and_dependent_alternative_rejects_a_valid_prefix"),
        ("ignore-conflicts", "resources.rs", "if conflict {", "if false && conflict {",
         "resources::tests::late_conflicts_reject_even_when_attributes_or_roles_differ"),
        ("allow-trailing-bytes", "resources.rs", "if offset != bytes.len() {",
         "if false && offset != bytes.len() {",
         "resources::tests::end_tag_is_complete_unique_and_terminal"),
    ]
    for name, file_name, original, replacement, test in controls:
        directory = Path(temporary) / name
        directory.mkdir()
        shutil.copytree(SOURCE.with_suffix(""), directory / "resources")
        control = directory / file_name
        body = SOURCE.read_text()
        assert body.count(original) == 1, name
        control.write_text(body.replace(original, replacement))
        executable = directory / "control"
        subprocess.run([rustc, "--edition=2024", "--test", "-D", "warnings", "-C", "overflow-checks=yes",
                        str(control), "-o", str(executable)], check=True)
        observed = subprocess.run([str(executable), "--exact", test.removeprefix("resources::")],
                                  capture_output=True, text=True, timeout=15)
        diagnostic = observed.stdout + observed.stderr
        assert observed.returncode == 101 and "1 failed" in diagnostic and (
            "assertion" in diagnostic or "unexpected accepted resources" in diagnostic), (name, observed)
        print(f"unsafe control {name}: rejected by {test}", flush=True)
