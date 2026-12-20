#!/usr/bin/env python3
"""Analyze complete short CQ waits in a post-verdict, stopped DEBUG_TRACE image."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import struct

CAPACITY = 16384
ENTER, PREPARED, PARK, TIMEOUT, RETURN, RATE = range(0xC00070, 0xC00076)
FIRED, DISPATCH = 0xC00031, 0xC00040


def records(data):
    assert len(data) == 8 + CAPACITY * 56, "unexpected trace size"
    total, = struct.unpack_from("<Q", data)
    rows, unavailable = [], 0
    for logical in range(max(0, total - CAPACITY), total):
        sequence, *row = struct.unpack_from("<7Q", data, 8 + logical % CAPACITY * 56)
        if sequence != (2 * logical + 2) & ((1 << 64) - 1):
            unavailable += 1
        else:
            rows.append(tuple(row))  # tick, tag, LP, a, b, c
    return total, unavailable, rows


def summarize(values):
    values = sorted(values)
    return dict(count=len(values), mean=round(sum(values) / len(values), 3),
                p50=round(values[(len(values)-1)//2], 3),
                p95=round(values[(len(values)-1)*95//100], 3), max=round(values[-1], 3))


def analyze(data, asid):
    total, unavailable, rows = records(data)
    # Cross-LP reservation order need not match hardware-counter order.
    rows.sort(key=lambda r: r[0])
    active, completed, rejected = {}, [], Counter()
    fired, dispatches = defaultdict(list), defaultdict(list)
    for row in rows:
        tick, tag, lp, a, b, c = row
        if tag == FIRED:
            fired[(a, lp)].append(tick)
        elif tag == DISPATCH:
            dispatches[b].append(tick)  # Existing tag b is incoming TID, not generation.
        elif tag == ENTER:
            if a in active:
                rejected["overlapping-entry"] += 1
            active.pop(a, None)
            if b == asid:
                assert 1 <= c <= 10
                active[a] = [row]
        elif tag in (PREPARED, PARK, TIMEOUT, RATE, RETURN) and a in active:
            active[a].append(row)
            if tag == RETURN:
                completed.append(active.pop(a))
    rejected["incomplete-at-end"] = len(active)
    phases, accepted = defaultdict(list), []
    statuses = Counter(episode[-1][4] for episode in completed)
    for episode in completed:
        groups = defaultdict(list)
        for row in episode:
            groups[row[1]].append(row)
        if episode[-1][4] != 1:
            rejected["non-timeout-return"] += 1
            continue
        if any(len(groups[tag]) != 1 for tag in (ENTER, RATE, PREPARED, PARK, TIMEOUT, RETURN)):
            rejected["missing-or-repeated-stage"] += 1
            continue
        entry, rate, prep, park, callback, end = [groups[tag][0] for tag in
                                                (ENTER, RATE, PREPARED, PARK, TIMEOUT, RETURN)]
        hz, deadline = rate[4], prep[5]
        assert hz > 0 and rate[5] == end[5] != 0
        assert prep[3:] == park[3:] == callback[3:], "generation/deadline mismatch"
        # A complete entry/return episode retains this exact live thread; the
        # incoming-TID dispatch cannot refer to a recycled generation inside it.
        selected = [t for t in fired[(deadline, callback[2])] if park[0] <= t <= callback[0]]
        dispatched = [t for t in dispatches[entry[3]] if callback[0] <= t <= end[0]]
        if len(selected) != 1 or not dispatched:
            rejected["ambiguous-or-missing-selection-dispatch"] += 1
            continue
        selection, dispatch = selected[0], dispatched[0]
        capture = deadline - entry[5] * hz // 1000
        assert entry[0] <= capture <= prep[0] <= park[0] <= deadline <= selection <= callback[0] <= dispatch <= end[0]
        values = dict(entry_to_capture=capture-entry[0], capture_to_prepared=prep[0]-capture,
                      prepared_to_park=park[0]-prep[0], deadline_to_selection=selection-deadline,
                      selection_to_callback=callback[0]-selection, callback_to_dispatch=dispatch-callback[0],
                      dispatch_to_return=end[0]-dispatch,
                      entry_to_return=end[0]-entry[0],
                      beyond_requested=end[0]-entry[0]-entry[5]*hz//1000)
        for name, ticks in values.items():
            phases[name].append(ticks * 1e6 / hz)
        accepted.append(dict(tid=entry[3], generation=prep[4], deadline=deadline,
                             entry_tick=entry[0], timeout_ms=entry[5], counter_hz=hz))
    assert accepted, "no complete unambiguous deadline episodes"
    return dict(total_records=total, retained_records=len(rows), unavailable_slots=unavailable,
                complete_cq_calls=len(completed), return_statuses=dict(statuses),
                rejected_episodes=dict(rejected), accepted_deadline_episodes=len(accepted),
                phases_us={k: summarize(v) for k, v in phases.items()}, episodes=accepted)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="native runner result.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record = json.loads(args.capture.read_text())
    metadata = record["wait_trace"]
    data = (args.capture.parent / "wait-trace.bin").read_bytes()
    assert hashlib.sha256(data).hexdigest() == metadata["sha256"]
    assert hashlib.sha256((args.capture.parent / "kernel.elf").read_bytes()).hexdigest() == metadata["kernel_sha256"]
    result = analyze(data, metadata["asid"])
    result.update(asid=metadata["asid"], campaign_outcome=record["outcome"],
                  trigger=metadata["trigger"], service_ready=metadata["service_ready"],
                  trace_sha256=metadata["sha256"], kernel_sha256=metadata["kernel_sha256"])
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "episodes"}, indent=2))


if __name__ == "__main__":
    main()
