#!/usr/bin/env python3
"""Extract complete AML-table fixtures from a successful native boot capture."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

MAX_BYTES = 1024 * 1024
MAX_LOG_BYTES = 16 * 1024 * 1024
LINE = re.compile(rb"(?:\[\+\s*[0-9]+\.[0-9]+\]\s*)?(KNYTOS_ACPI_[^\r\n]*)")
HEADER = re.compile(rb"KNYTOS_ACPI_TABLE index=([0-9]{1,3}) signature=(DSDT|SSDT) source=(0x[0-9a-f]{1,16}) length=([0-9]{1,5})")
DATA = re.compile(rb"KNYTOS_ACPI_DATA index=([0-9]{1,3}) offset=([0-9]{1,5}) hex=([0-9a-f]{2,64})")
BOUNDS = rb"count=([0-9]{1,3}) bytes=([0-9]{1,7})"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def parse(data):
    require(len(data) <= MAX_LOG_BYTES, "serial capture exceeds limit")
    require(data.endswith(b"\n"), "partial serial line")
    expected = None
    active = None
    complete = False
    tables = []
    total = 0
    for raw in data.splitlines():
        match = LINE.fullmatch(raw)
        if match is None:
            require(b"KNYTOS_ACPI_" not in raw, "malformed capture line")
            continue
        line = match[1]
        begin = re.fullmatch(rb"KNYTOS_ACPI_CAPTURE_BEGIN " + BOUNDS, line)
        end = re.fullmatch(rb"KNYTOS_ACPI_CAPTURE_END " + BOUNDS, line)
        header = HEADER.fullmatch(line)
        chunk = DATA.fullmatch(line)
        table_end = re.fullmatch(rb"KNYTOS_ACPI_TABLE_END index=([0-9]{1,3})", line)
        if begin:
            require(expected is None, "repeated capture")
            expected = tuple(int(value) for value in begin.groups())
            require(1 <= expected[0] <= 256 and 36 <= expected[1] <= MAX_BYTES, "capture bounds")
            continue
        require(expected is not None and not complete, "capture order")
        if header:
            index, signature, source, length = header.groups()
            index, source, length = int(index), int(source, 16), int(length)
            require(active is None and index == len(tables) and index < expected[0], "table order")
            require(signature == (b"DSDT" if index == 0 else b"SSDT"), "AML table order")
            require(36 <= length <= 65536 and 0 < source < 2**64 - length, "table bounds")
            require(total + length <= expected[1], "aggregate bytes")
            active = {"index": index, "signature": signature.decode(), "source": source,
                      "length": length, "data": bytearray()}
        elif chunk:
            index, offset, encoded = chunk.groups()
            require(active is not None and int(index) == active["index"], "chunk table")
            require(int(offset) == len(active["data"]), "chunk offset")
            require(len(encoded) % 2 == 0, "odd hex length")
            decoded = bytes.fromhex(encoded.decode())
            require(len(decoded) == min(32, active["length"] - len(active["data"])), "chunk length")
            active["data"].extend(decoded)
        elif table_end:
            require(active is not None and int(table_end[1]) == active["index"], "table end order")
            body = bytes(active["data"])
            require(len(body) == active["length"] and body[:4].decode() == active["signature"], "table identity")
            require(struct.unpack_from("<I", body, 4)[0] == len(body) and sum(body) % 256 == 0, "table integrity")
            total += len(body)
            active["data"] = body
            tables.append(active)
            active = None
        elif end:
            require(active is None and (len(tables), total) == expected, "incomplete tables")
            require(tuple(int(value) for value in end.groups()) == expected, "capture totals")
            complete = True
        else:
            raise ValueError("unknown capture record")
    require(complete, "capture did not complete")
    return tables


def extract(diagnostics, output):
    manifest = json.loads((diagnostics / "manifest.json").read_text())
    artifacts = json.loads((diagnostics / "artifacts.json").read_text())
    result = json.loads((diagnostics / "result.json").read_text())
    require(result["reason"] == "complete", "native boot did not complete")
    require(manifest["arch"] in ("aarch64", "x86_64"), "unsupported capture architecture")
    with (diagnostics / "serial.log").open("rb") as stream:
        serial = stream.read(MAX_LOG_BYTES + 1)
    require(hashlib.sha256(serial).hexdigest() == artifacts["serial.log"], "serial artifact mismatch")
    require(manifest["kernel_sha256"] == artifacts["kernel.elf"], "kernel artifact mismatch")
    tables = parse(serial)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    records = []
    for table in tables:
        body = table.pop("data")
        name = "dsdt.aml" if table["index"] == 0 else f'ssdt-{table["index"] - 1:03}.aml'
        (output / name).write_bytes(body)
        (output / name).chmod(0o400)
        records.append({**table, "file": name, "sha256": hashlib.sha256(body).hexdigest()})
    record = {"format": "KNYTOS_ACPI_CAPTURE", "arch": manifest["arch"],
              "kernel_sha256": manifest["kernel_sha256"], "serial_sha256": artifacts["serial.log"],
              "boot_manifest_sha256": hashlib.sha256((diagnostics / "manifest.json").read_bytes()).hexdigest(),
              "tables": records}
    temporary = output / "manifest.pending"
    temporary.write_text(json.dumps(record, indent=2) + "\n")
    temporary.replace(output / "manifest.json")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnostics", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record = extract(args.diagnostics, args.output)
    print(f'Extracted {len(record["tables"])} complete AML tables for {record["arch"]}')


if __name__ == "__main__":
    main()
