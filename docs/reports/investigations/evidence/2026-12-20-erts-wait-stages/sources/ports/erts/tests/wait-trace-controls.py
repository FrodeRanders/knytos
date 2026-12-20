#!/usr/bin/env python3
"""Synthetic identity, coverage and arithmetic controls for wait attribution."""
import importlib.util
import json
from pathlib import Path
import struct

source = Path(__file__).with_name("check-wait-trace.py")
spec = importlib.util.spec_from_file_location("wait_trace", source)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def image(rows, start=0, incomplete=None):
    data = bytearray(8 + probe.CAPACITY * 56)
    struct.pack_into("<Q", data, 0, start + len(rows))
    for logical in range(max(0, start - probe.CAPACITY + len(rows)), start):
        struct.pack_into("<7Q", data, 8 + logical % probe.CAPACITY * 56, 2*logical+2, 0, 0, 0, 0, 0, 0)
    for index, row in enumerate(rows):
        logical = start + index
        struct.pack_into("<7Q", data, 8 + logical % probe.CAPACITY * 56,
                         2*logical + (1 if index == incomplete else 2), *row)
    return data


rows = [(1000, probe.ENTER, 1, 42, 18, 2), (1001, probe.RATE, 1, 42, 1000000, 99),
        (1030, probe.PREPARED, 1, 42, 7, 3010), (1040, probe.PARK, 1, 42, 7, 3010),
        (3800, probe.FIRED, 1, 3010, 1, 0), (3820, probe.TIMEOUT, 1, 42, 7, 3010),
        (3890, probe.DISPATCH, 1, 0, 42, 0), (3990, probe.RETURN, 1, 42, 1, 99)]
checks = []
for name, data in (("exact-phases", image(rows)), ("wrapped-ring", image(rows, probe.CAPACITY+3))):
    result = probe.analyze(data, 18)
    assert result["accepted_deadline_episodes"] == 1
    assert result["phases_us"]["deadline_to_selection"]["mean"] == 790
    assert result["phases_us"]["beyond_requested"]["mean"] == 990
    checks.append(dict(name=name, passed=True))
generation = rows.copy()
generation[5] = (*rows[5][:4], 8, 3010)
early = rows.copy()
early[4] = (3000, *rows[4][1:])
for name, data, asid in (
        ("wrong-asid", image(rows), 19), ("uncommitted-stage", image(rows, incomplete=2), 18),
        ("missing-park", image(rows[:3]+rows[4:]), 18),
        ("repeated-preparation", image(rows[:3]+[rows[2]]+rows[3:]), 18),
        ("wrong-generation", image(generation), 18),
        ("duplicate-selection", image(rows[:5]+[rows[4]]+rows[5:]), 18),
        ("early-selection", image(early), 18), ("missing-return", image(rows[:-1]), 18)):
    try:
        probe.analyze(data, asid)
    except AssertionError:
        checks.append(dict(name=name, passed=True))
    else:
        raise AssertionError("accepted invalid attribution: " + name)
print(json.dumps(dict(controls=checks), indent=2))
