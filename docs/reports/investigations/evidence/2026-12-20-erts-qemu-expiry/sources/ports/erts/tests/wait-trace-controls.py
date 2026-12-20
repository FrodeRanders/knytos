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
extra = [(3500, probe.IRQ_BEGIN, 1, 3010, 5, 0x12345),
         (3791, probe.SCAN_BEGIN, 1, 3790, 3010, 1),
         (3805, probe.SCAN_END, 1, 3790, 0, 0), (3840, probe.IRQ_END, 1, 0, 0, 0)]


def irq_result(additions):
    return probe.analyze(image(sorted(rows + additions)), 18, timer_irq=True)["timer_irq"]


result = irq_result(extra)
assert result["selection_sources"] == {"qualified-timer-irq": 1}
assert result["phases_us"]["target_to_irq_branch"]["mean"] == 490
assert result["phases_us"]["irq_branch_to_cutoff"]["mean"] == 290
assert result["phases_us"]["cutoff_to_selection"]["mean"] == 10
checks.append(dict(name="irq-stage-arithmetic", passed=True))
outside = [(500, probe.IRQ_BEGIN, 1, 300, 5, 0), (510, probe.IRQ_END, 1, 0, 0, 0),
           (4500, probe.IRQ_BEGIN, 1, 4000, 5, 0), (4510, probe.IRQ_END, 1, 0, 0, 0)]
assert irq_result(extra[1:3] + outside)["selection_sources"] == {"non-irq-scan": 1}
checks.append(dict(name="non-irq-scan-with-complete-context", passed=True))
for name, additions, reason in (
        ("missing-irq-end", extra[:-1], "truncated-or-ambiguous-irq-context"),
        ("missing-irq-begin", extra[1:], "truncated-or-ambiguous-irq-context"),
        ("missing-scan-end", extra[:2]+extra[3:], "missing-or-ambiguous-scan"),
        ("cross-lp-irq", [(3500, probe.IRQ_BEGIN, 0, 3010, 5, 0), *extra[1:3],
                          (3840, probe.IRQ_END, 0, 0, 0, 0)], "truncated-or-ambiguous-irq-context"),
        ("comparator-after-target", [(3500, probe.IRQ_BEGIN, 1, 3020, 5, 0), *extra[1:]], "comparator-after-target"),
        ("irq-before-target", [(3000, probe.IRQ_BEGIN, 1, 2990, 5, 0), *extra[1:]], "irq-before-target"),
        ("disabled-comparator", [(3500, probe.IRQ_BEGIN, 1, 3010, 4, 0), *extra[1:]], "irq-not-enabled-pending-or-drain-busy"),
        ("mismatched-scan-cutoff", [*extra[:2], (3805, probe.SCAN_END, 1, 3792, 0, 0), extra[3]], "unavailable-context")):
    result = irq_result(additions)
    assert result["selection_sources"] == {reason: 1}, (name, result)
    assert not result["phases_us"], name
    checks.append(dict(name=name, passed=True))
idle_row = (1100, probe.IDLE_WAIT, 1, 3010, 1, 0x3c0)


def idle_result(additions):
    return probe.analyze(image(sorted(rows + extra + additions)), 18, timer_irq=True,
                         idle_pc=0x12345)["idle_wait"]


result = idle_result([idle_row])
assert result["selection_sources"] == {"qualified-idle-interval": 1}
assert result["phases_us"]["idle_marker_to_target"]["mean"] == 1910
assert result["phases_us"]["target_to_irq_branch"]["mean"] == 490
checks.append(dict(name="idle-interval-arithmetic", passed=True))
for name, additions, reason in (
        ("intervening-irq", [idle_row, (2000, probe.OTHER_IRQ_BEGIN, 1, 35, 0, 0),
                             (2500, probe.OTHER_IRQ_END, 1, 35, 0, 0)], "intervening-acknowledged-irq"),
        ("unmatched-intervening-irq", [idle_row, (2000, probe.OTHER_IRQ_END, 1, 35, 0, 0)], "intervening-acknowledged-irq"),
        ("idle-after-target", [(3200, *idle_row[1:])], "idle-outside-park-target-interval"),
        ("idle-at-target", [(3010, *idle_row[1:])], "idle-outside-park-target-interval"),
        ("stale-idle-marker", [(1000, *idle_row[1:])], "idle-outside-park-target-interval"),
        ("idle-comparator-mismatch", [(1100, probe.IDLE_WAIT, 1, 3009, 1, 0)], "idle-comparator-mismatch-or-order"),
        ("idle-comparator-already-past", [(1100, probe.IDLE_WAIT, 1, 1000, 1, 0)], "idle-comparator-mismatch-or-order"),
        ("idle-timer-masked", [(1100, probe.IDLE_WAIT, 1, 3010, 3, 0)], "idle-timer-not-enabled-unmasked-future"),
        ("idle-timer-already-pending", [(1100, probe.IDLE_WAIT, 1, 3010, 5, 0)], "idle-timer-not-enabled-unmasked-future")):
    result = idle_result(additions)
    assert result["selection_sources"] == {reason: 1}, (name, result)
    assert not result["phases_us"], name
    checks.append(dict(name=name, passed=True))
result = idle_result([idle_row, (2000, probe.OTHER_IRQ_BEGIN, 0, 35, 0, 0)])
assert result["selection_sources"] == {"qualified-idle-interval": 1}
checks.append(dict(name="other-lp-irq-does-not-invalidate-idle", passed=True))
result = probe.analyze(image(sorted(rows+extra+[idle_row])),18,timer_irq=True,idle_pc=0x56789)
assert result["idle_wait"]["selection_sources"] == {"different-interrupted-pc": 1}
checks.append(dict(name="wrong-post-wfi-pc", passed=True))
print(json.dumps(dict(controls=checks), indent=2))
