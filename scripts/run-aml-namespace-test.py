#!/usr/bin/env python3
"""Qualify same-worker namespace observations with static post-query attributes."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("probe", ROOT / "scripts/run-aml-probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
spec = importlib.util.spec_from_file_location("firmware", ROOT / "scripts/run-aml-firmware-test.py")
firmware = importlib.util.module_from_spec(spec)
spec.loader.exec_module(firmware)


def resource(number=35):
    return f'Name (_CRS, ResourceTemplate () {{ Interrupt (ResourceConsumer, Level, ActiveLow, Shared) {{ {number} }} }})'


def fixture(*, source="LNKA", parent_sta="Name (_STA, 15)", link_sta="Name (_STA, 15)",
            link_hid='Name (_HID, EisaId ("PNP0C0F"))', link_crs=None, root_crs=None,
            extra="", inside="", before="", link=True):
    link_body = f'Device (LNKA) {{ {link_hid} {link_sta} {resource() if link_crs is None else link_crs} }}' if link else 'Name (LNKA, 42)'
    return f'''DefinitionBlock ("", "DSDT", 2, "KNYTOS", "NSBOUND", 1) {{
{before}
Scope (\\_SB) {{
{link_body}
{extra}
Device (PAR0) {{ Name (_HID, "KNY0001") {parent_sta}
Device (PCI0) {{
Name (_HID, EisaId ("PNP0A08"))
{resource(40) if root_crs is None else root_crs}
{inside}
Name (_PRT, Package () {{ Package () {{ 0xFFFF, 0, {source}, 0 }} }})
}}
}}
}}
}}
'''


def bounded_fixture(count, *, parents=False, large_buffers=False):
    definitions, rows = [], []
    for i in range(count):
        name = f"L{i:03}"
        crs = 'Name (_CRS, Buffer (1000) {})' if large_buffers else resource(35 + i)
        link = f'Device ({name}) {{ Name (_HID, "PNP0C0F") {crs} }}'
        if parents:
            parent = f"B{i:03}"
            definitions.append(f'Device ({parent}) {{ Name (_HID, "KNY0001") {link} }}')
            source = f"\\_SB.{parent}.{name}"
        else:
            definitions.append(link)
            source = f"\\_SB.{name}"
        rows.append(f"Package () {{ {((i // 4) << 16) | 0xffff}, {i % 4}, {source}, 0 }}")
    body = fixture(extra="\n".join(definitions))
    old = "Name (_PRT, Package () { Package () { 0xFFFF, 0, LNKA, 0 } })"
    assert body.count(old) == 1
    return body.replace(old, "Name (_PRT, Package () { " + ", ".join(rows) + " })")


def depth_fixture(count, *, cached=False):
    body = ""
    names = [f"D{i:03}" for i in range(count)]
    for name in reversed(names):
        body = f'Device ({name}) {{ Name (_HID, "PNP0C0F") {resource()} {body} }}'
    source = "\\_SB." + ".".join(names)
    result = fixture(extra=body, source=source)
    if cached:
        old = f"Name (_PRT, Package () {{ Package () {{ 0xFFFF, 0, {source}, 0 }} }})"
        first = "\\_SB." + ".".join(names[:3])
        new = f"Name (_PRT, Package () {{ Package () {{ 0xFFFF, 0, {first}, 0 }}, Package () {{ 0xFFFF, 1, {source}, 0 }} }})"
        assert result.count(old) == 1
        result = result.replace(old, new)
    return result


def validate(observed, expected):
    observation = observed.get("observation", {})
    if expected != "accepted":
        probe.require(observation.get("accepted") is False and observation.get("reason") == expected and
                      "kind" not in observation and "namespace" not in observation, observed)
        return
    probe.require(observation.get("accepted") and observation["retained_bytes"] == 0 and
                  observation["retained_allocations"] == 0 and observation["denied_accesses"] == 0, observed)
    graph = observation["namespace"]
    probe.require(len(graph["nodes"]) <= 64 and len(graph["links"]) <= 32 and graph["steps"] <= 512 and
                  len(graph["row_links"]) == len(observation["package"]), graph)
    nodes = graph["nodes"]
    paths = []
    for i, node in enumerate(nodes):
        path = bytes.fromhex(node["path_hex"])
        probe.require(2 <= len(path) <= 64 and path.startswith(b"\\") and path.endswith(b"\0") and
                      path not in paths, node)
        paths.append(path)
        probe.require(node["parent"] is None or 0 <= node["parent"] < i, node)
        if node["device"]:
            probe.require(node["sta"] & 11 == 11 and node["sta"] & ~31 == 0 and
                          (not node["sta_default"] or node["sta"] == 15), node)
    probe.require(0 <= graph["scope"] < len(nodes) and nodes[graph["scope"]]["device"], graph)
    scope = paths[graph["scope"]]
    probe.require(bytes.fromhex(graph["query_hex"]) == scope[:-1] + b"._PRT\0", graph)
    probe.require(graph["crs"]["kind"] == 3, graph)
    for link in graph["links"]:
        probe.require(0 <= link["node"] < len(nodes) and nodes[link["node"]]["device"] and
                      link["crs"]["kind"] == 3, link)
    for row, index in zip(observation["package"], graph["row_links"]):
        source = row["package"][2]
        if source["kind"] == 1:
            probe.require(source["integer"] == 0 and index is None, (row, index))
        else:
            probe.require(source["kind"] == 2 and source["namepath"] is True and
                          isinstance(index, int) and 0 <= index < len(graph["links"]), (row, index))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".dependencies/uacpi-evaluation")
    parser.add_argument("--capture", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {"passed": False, "scope": "host same-worker namespace snapshot; static post-query members only; no native admission",
              "synthetic": [], "firmware": [], "controls": []}
    try:
        result["sources_sha256"] = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                                    for p in [Path(__file__).resolve(), ROOT / "scripts/run-aml-probe.py",
                                              ROOT / "scripts/run-aml-firmware-test.py", ROOT / "scripts/tests/test-acpi-routing.py",
                                              *sorted(probe.PROBE.rglob("*"))] if p.is_file() and p.suffix != ".md"}
        result["clang"] = subprocess.check_output(["clang", "--version"], text=True)
        result["iasl"] = subprocess.check_output(["iasl", "-v"], text=True)
        result["pin"] = probe.materialize(args.source, output / "engine")
        binary = output / "probe"
        probe.build(output / "engine", binary, output / "build.log", patched=True)
        result["binary_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
        cases = [
            ("relative", fixture(), "accepted"),
            ("absolute", fixture(source="\\_SB.LNKA"), "accepted"),
            ("parents", fixture(source="^^LNKA"), "accepted"),
            ("sta-default", fixture(parent_sta="", link_sta=""), "accepted"),
            ("shadow", fixture(inside=f'Device (LNKA) {{ Name (_HID, "PNP0C0F") {resource(36)} }}'), "accepted"),
            ("direct", fixture(source="Zero"), "accepted"),
            ("parent-disabled", fixture(parent_sta="Name (_STA, 0)"), "namespace-disabled"),
            ("link-disabled", fixture(link_sta="Name (_STA, 9)"), "namespace-disabled"),
            ("status-reserved", fixture(link_sta="Name (_STA, 0x20)"), "namespace-status"),
            ("status-method", fixture(link_sta="Method (_STA, 0) { While (One) {} Return (15) }"), "namespace-method"),
            ("resources-method", fixture(link_crs='Method (_CRS, 0) { Return (Buffer () {0x79, 0}) }'), "namespace-method"),
            ("root-resources-method", fixture(root_crs='Method (_CRS, 0) { Return (Buffer () {0x79, 0}) }'), "namespace-method"),
            ("identity-method", fixture(link_hid='Method (_HID, 0) { Return ("PNP0C0F") }'), "namespace-method"),
            ("wrong-identity", fixture(link_hid='Name (_HID, "KNY00001")'), "namespace-identity"),
            ("wrong-target-type", fixture(link=False), "namespace-type"),
            ("literal-source", fixture(source='"LNKA"'), "namespace-source"),
            ("nonzero-source", fixture(source="One"), "namespace-source"),
            ("alias", fixture(source="LNKB", extra="Alias (LNKA, LNKB)"), "namespace-alias"),
            ("link-capacity", bounded_fixture(33), "namespace-limit"),
            ("node-capacity", bounded_fixture(32, parents=True), "namespace-limit"),
            ("shared-result-bytes", bounded_fixture(4, large_buffers=True), "result-limit"),
            ("maximum-depth", depth_fixture(7), "accepted"),
            ("cached-depth", depth_fixture(8, cached=True), "namespace-limit"),
        ]
        for name, body, expected in cases:
            source = output / f"{name}.asl"
            # Deliberately malformed Source fields must reach our boundary;
            # bypass only iasl's reserved-_PRT check, then reseal the SDT.
            malformed_source = name in ("literal-source", "nonzero-source")
            source.write_text(body.replace("_PRT", "RTPK") if malformed_source else body)
            probe.run(["iasl", "-p", output / name, source], output / "iasl.log")
            table = output / f"{name}.aml"
            if malformed_source:
                data = bytearray(table.read_bytes())
                probe.require(data.count(b"RTPK") == 1, name)
                data = data.replace(b"RTPK", b"_PRT")
                data[9] = 0
                data[9] = -sum(data) & 255
                table.write_bytes(data)
            observed = probe.evaluate(binary, output / f"{name}.aml", "\\_SB.PAR0.PCI0._PRT",
                                      output / f"{name}.log", namespace=True)
            observed.update(case=name, expected=expected, malformed_source_patch=malformed_source,
                            asl_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                            aml_sha256=hashlib.sha256(table.read_bytes()).hexdigest())
            result["synthetic"].append(observed)
            (output / "observations.json").write_text(json.dumps(result, indent=2) + "\n")
            validate(observed, expected)
            if expected == "accepted" and name != "direct":
                graph = observed["observation"]["namespace"]
                link = graph["links"][graph["row_links"][0]]
                path = bytes.fromhex(graph["nodes"][link["node"]]["path_hex"])
                expected_path = ("\\_SB_." + ".".join(f"D{i:03}" for i in range(7)) + "\0").encode() if name == "maximum-depth" else (
                    b"\\_SB_.PAR0.PCI0.LNKA\0" if name == "shadow" else b"\\_SB_.LNKA\0")
                probe.require(path == expected_path, path)
        for i, capture in enumerate(args.capture):
            directory = output / f"firmware-{i}"
            directory.mkdir()
            manifest, snapshots, identities = firmware.inputs(capture, directory)
            expected = "accepted" if manifest["arch"] == "aarch64" else "allocation-limit"
            observed = probe.evaluate(binary, snapshots[0], "\\_SB.PCI0._PRT", directory / "namespace.log",
                                      ssdts=snapshots[1:], namespace=True)
            observed.update(capture=manifest, inputs=identities, expected=expected)
            result["firmware"].append(observed)
            (output / "observations.json").write_text(json.dumps(result, indent=2) + "\n")
            validate(observed, expected)
        controls = [
            ("disabled-parent", "if ((flags & 11) != 11)", "if (0 && (flags & 11) != 11)", "parent-disabled", True),
            ("wrong-hid", "if (!matches) status", "if (0 && !matches) status", "wrong-identity", True),
            ("naive-lookup", "status = uacpi_object_resolve_as_aml_namepath(source, scope, &target);",
             "uacpi_data_view text; status = uacpi_object_get_string(source, &text); "
             "if (status == UACPI_STATUS_OK) status = uacpi_namespace_node_find(scope, text.text, &target);",
             "relative", False),
            ("cached-depth", "if (record->depth > NAMESPACE_DEPTH)",
             "if (0 && record->depth > NAMESPACE_DEPTH)", "cached-depth", True),
        ]
        for name, original, replacement, case, accepted in controls:
            adapter = output / f"adapter-{name}"
            shutil.copytree(probe.PROBE, adapter)
            header = adapter / "namespace_probe.h"
            body = header.read_text()
            probe.require(body.count(original) == 1, name)
            header.write_text(body.replace(original, replacement))
            executable = output / f"control-{name}"
            probe.build(output / "engine", executable, output / f"control-{name}-build.log", patched=False, adapter=adapter)
            observed = probe.evaluate(executable, output / f"{case}.aml", "\\_SB.PAR0.PCI0._PRT",
                                      output / f"control-{name}.log", namespace=True)
            observed.update(case=name, expected_accepted=accepted)
            result["controls"].append(observed)
            probe.require(observed.get("observation", {}).get("accepted") is accepted, observed)
        result["passed"] = True
    finally:
        (output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f'Passed {len(result["synthetic"])} synthetic and {len(result["firmware"])} firmware cases, {len(result["controls"])} controls')


if __name__ == "__main__":
    main()
