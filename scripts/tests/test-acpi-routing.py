#!/usr/bin/env python3
"""Exercise complete PCI routing descriptions with the production Rust parsers.

Captured packages are copied observations, not live interpreter objects. Link
associations below are fixture assertions; this is not namespace resolution or
a native routing qualification. x86 allocation-limit rejections stay rejected.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]
ACPI = ROOT / "crates/catten/src/environment/acpi"
SOURCE = ACPI / "routing.rs"
FIRMWARE = ROOT / "docs/reports/audits/evidence/2026-12-30-aml-firmware/firmware/results.json"
channel = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
rustc = subprocess.check_output(["rustup", "which", "--toolchain", channel, "rustc"], text=True).strip()


def rust_bytes(body):
    return "&[" + ",".join(str(byte) for byte in body) + "]"


def value(observation):
    kind = observation["kind"]
    if kind == 1:
        return f'Value::Integer({observation["integer"]})'
    if kind == 2:
        assert isinstance(observation["namepath"], bool)
        tag = str(observation["namepath"]).lower()
        return f'Value::String {{ bytes: {rust_bytes(bytes.fromhex(observation["hex"]))}, namepath: {tag} }}'
    if kind == 4:
        return "Value::Package(&[" + ",".join(value(item) for item in observation["package"]) + "])"
    raise AssertionError(f"unexpected captured routing value kind {kind}")


def captured_test():
    data = json.loads(FIRMWARE.read_text())
    assert data["passed"] is True and len(data["profiles"]) == 3
    arm = data["profiles"][0]
    assert arm["capture"]["arch"] == "aarch64"
    captured = next(result for result in arm["results"] if result["case"] == "pci-routing")["observation"]
    assert captured["accepted"] and len(captured["package"]) == 128
    links = []
    for i in range(4):
        observation = next(result for result in arm["results"] if result["case"] == f"link-{i}")["observation"]
        assert observation["accepted"] and observation["kind"] == 3
        links.append(f'resources::parse({rust_bytes(bytes.fromhex(observation["hex"]))}).unwrap()')
    for profile in data["profiles"][1:]:
        assert profile["capture"]["arch"] == "x86_64"
        rejection = next(result for result in profile["results"] if result["case"] == "pci-routing")["observation"]
        assert rejection["accepted"] is False and rejection["reason"] == "allocation-limit"
        assert rejection["peak_allocations"] == 4096 and "package" not in rejection
    digest = hashlib.sha256(json.dumps(captured["package"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    print(f"Arm copied routing package: 128 rows, canonical JSON sha256={digest}", flush=True)
    print("Intel/AMD captured routing evaluations remain allocation-limit rejections; no value substituted.", flush=True)
    return f'''use routing::{{Value, Source, Pin}};
#[test]
fn captured_arm_routes_and_fixture_link_descriptors() {{
    let value = {value(captured)};
    let table = routing::parse(&value, b"\\\\_SB_.PCI0\\0").unwrap();
    assert_eq!(table.len(), 128);
    let links = [{','.join(links)}];
    let names: [&[u8]; 4] = [b"L000\\0", b"L001\\0", b"L002\\0", b"L003\\0"];
    let pins = [Pin::IntA, Pin::IntB, Pin::IntC, Pin::IntD];
    for (i, route) in table.iter().enumerate() {{
        assert_eq!(usize::from(route.device), i / 4);
        assert_eq!(route.pin, pins[i % 4]);
        let expected = (i / 4 + i % 4) % 4;
        let Source::Link {{ path, descriptor_index }} = route.source else {{ panic!() }};
        assert_eq!(path.as_bytes(), names[expected]);
        assert_eq!(descriptor_index, 0);
        assert_eq!(route.source.select_link_descriptor(&links[expected]), Ok(resources::Interrupt {{
            number: resources::InterruptNumber::Global(35 + expected as u32),
            trigger: resources::Trigger::Level, polarity: resources::Polarity::High,
            shared: false, wake_capable: false,
        }}));
    }}
}}
'''


def namespace_tests(path):
    result = json.loads(path.read_text())
    assert result["passed"] is True
    cases = []
    for item in [*result["synthetic"], *result["firmware"]]:
        observation = item["observation"]
        if not observation["accepted"]:
            assert "namespace" not in observation
            continue
        graph = observation["namespace"]
        scope = bytes.fromhex(graph["nodes"][graph["scope"]]["path_hex"])
        rows = ",".join("None" if index is None else f"Some({index})" for index in graph["row_links"])
        resources = ",".join(f'resources::parse({rust_bytes(bytes.fromhex(link["crs"]["hex"]))}).unwrap()'
                             for link in graph["links"])
        case = item.get("case", "firmware")
        number = "36" if case == "shadow" else ("35 + (i / 4 + i % 4) as u32 % 4" if case == "firmware" else "35")
        cases.append(f'''#[test] fn namespace_observation_{len(cases)}() {{
let observation = {value(observation)};
let table = routing::parse(&observation, {rust_bytes(scope)}).unwrap();
assert_eq!(table.scope().as_bytes(), {rust_bytes(scope)});
assert_eq!(table.len(), {len(graph['row_links'])});
let _root = resources::parse({rust_bytes(bytes.fromhex(graph['crs']['hex']))}).unwrap();
let links: [resources::Resources; {len(graph['links'])}] = [{resources}];
let row_links: [Option<usize>; {len(graph['row_links'])}] = [{rows}];
for (i, route) in table.iter().enumerate() {{
    match (route.source, row_links[i]) {{
        (Source::Direct {{ .. }}, None) => {{}},
        (Source::Link {{ .. }}, Some(index)) => {{
            let selected = route.source.select_link_descriptor(links.get(index).unwrap()).unwrap();
            assert_eq!(selected.number, resources::InterruptNumber::Global({number}));
        }},
        _ => panic!("route/link association mismatch"),
    }}
}}
}}''')
    assert len(cases) == 8
    print("Checking eight same-worker namespace observations through the production Rust parsers.", flush=True)
    return "\n".join(cases)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--namespace", type=Path, help="also consume a qualified same-worker namespace results.json")
args = parser.parse_args()


with tempfile.TemporaryDirectory(prefix="knytos-acpi-routing-") as temporary:
    directory = Path(temporary)

    def compile_parser(path, name, extra=""):
        harness = directory / f"{name}.rs"
        harness.write_text(f'''#[path = "{ACPI / 'resources.rs'}"] pub mod resources;
#[path = "{path}"] pub mod routing;
{extra}
''')
        binary = directory / f"{name}-bin"
        subprocess.run([rustc, "--edition=2024", "--test", "-D", "warnings", "-C", "overflow-checks=yes",
                        str(harness), "-o", str(binary)], check=True)
        return binary

    extra = captured_test()
    if args.namespace:
        extra += namespace_tests(args.namespace)
    binary = compile_parser(SOURCE, "routing-test", extra)
    subprocess.run([str(binary)], check=True, timeout=15)
    controls = [
        ("nonzero-direct", "Value::Integer(0) =>", "Value::Integer(_) =>",
         "routing::tests::nonzero_integer_and_literal_sources_reject_complete_table"),
        ("untagged-path", "namepath: true", "namepath: _",
         "routing::tests::nonzero_integer_and_literal_sources_reject_complete_table"),
        ("duplicate-route", "old.device == route.device && old.pin == route.pin",
         "false && old.device == route.device && old.pin == route.pin",
         "routing::tests::repeated_device_pin_rejects_even_identical_and_late_entries"),
        ("interrupt-ordinal", "resources.descriptor(*descriptor_index)",
         "resources.iter().filter(|r| matches!(r, Resource::Interrupt(_))).nth(*descriptor_index as usize)",
         "routing::tests::link_index_selects_the_exact_descriptor_and_retains_isa_identity"),
    ]
    for name, original, replacement, test in controls:
        copy = directory / name
        copy.mkdir()
        shutil.copytree(SOURCE.with_suffix(""), copy / "routing")
        changed = copy / "routing.rs"
        body = SOURCE.read_text()
        assert body.count(original) == 1, name
        changed.write_text(body.replace(original, replacement))
        executable = compile_parser(changed, name)
        observed = subprocess.run([str(executable), "--exact", test], capture_output=True, text=True, timeout=15)
        diagnostic = observed.stdout + observed.stderr
        assert observed.returncode == 101 and "1 failed" in diagnostic and (
            "assertion" in diagnostic or "on an `Ok` value" in diagnostic), (name, observed)
        print(f"unsafe control {name}: rejected by {test}", flush=True)
