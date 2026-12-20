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
IRQ_BEGIN, IRQ_END, SCAN_BEGIN, SCAN_END = range(0xC00076, 0xC0007A)
IDLE_WAIT, OTHER_IRQ_BEGIN, OTHER_IRQ_END = range(0xC0007A, 0xC0007D)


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


def timer_context(rows):
    """Only complete, nonoverlapping same-LP intervals can establish context."""
    opened, intervals, boundaries = {}, defaultdict(list), defaultdict(list)
    invalid, counts = set(), Counter()
    for row in rows:
        tick, tag, lp, a, b, c = row
        if tag not in (IRQ_BEGIN, IRQ_END, SCAN_BEGIN, SCAN_END):
            continue
        family = "irq" if tag in (IRQ_BEGIN, IRQ_END) else "scan"
        key = family, lp
        boundaries[key].append(tick)
        if tag in (IRQ_BEGIN, SCAN_BEGIN):
            if key in opened:
                invalid.add(key)
                counts["overlapping-" + family] += 1
            opened[key] = row
        else:
            start = opened.pop(key, None)
            if start is None:
                counts["missing-" + family + "-begin"] += 1
                if len(boundaries[key]) > 1:
                    invalid.add(key)  # Only the retained prefix may start mid-interval.
            elif family == "scan" and start[3] != a:
                invalid.add(key)
                counts["mismatched-scan-cutoff"] += 1
            else:
                intervals[key].append((start, row))
    for family, lp in opened:
        counts["missing-" + family + "-end"] += 1
    assert intervals, "capture has no timer IRQ/scan records"
    return intervals, boundaries, invalid, counts


def selection_context(context, unavailable, deadline, park, selection, lp):
    intervals, boundaries, invalid, _ = context
    if unavailable or ("scan", lp) in invalid or ("irq", lp) in invalid:
        return dict(source="unavailable-context")
    scans = [(start, end) for start, end in intervals[("scan", lp)]
             if park <= start[3] <= start[0] <= selection <= end[0]]
    if len(scans) != 1:
        return dict(source="missing-or-ambiguous-scan")
    scan, scan_end = scans[0]
    irqs = [(start, end) for start, end in intervals[("irq", lp)]
            if start[0] <= scan[3] and scan_end[0] <= end[0]]
    if len(irqs) != 1:
        limits = boundaries[("irq", lp)]
        overlaps = any(start[0] <= scan_end[0] and scan[3] <= end[0]
                       for start, end in intervals[("irq", lp)])
        # Bound non-IRQ classification on both sides by retained IRQ records.
        # An absent prefix/suffix or partial IRQ is unknown, never reconciliation.
        complete_bounds = any(end[0] < scan[3] for _, end in intervals[("irq", lp)]) and any(
            scan_end[0] < start[0] for start, _ in intervals[("irq", lp)])
        return dict(source="non-irq-scan" if limits and complete_bounds and not overlaps
                    else "truncated-or-ambiguous-irq-context", cutoff=scan[3])
    irq, irq_end = irqs[0]
    if irq_end[3] != 0 or irq[4] & 7 != 5:
        return dict(source="irq-not-enabled-pending-or-drain-busy")
    if irq[3] > deadline:
        return dict(source="comparator-after-target")
    if irq[0] < deadline:
        return dict(source="irq-before-target")
    assert deadline <= irq[0] <= scan[3] <= selection
    return dict(source="qualified-timer-irq", irq_tick=irq[0], cutoff=scan[3],
                selection_tick=selection, comparator=irq[3], control=irq[4], interrupted_pc=irq[5])


def idle_post_wfi_pc(image, symbols):
    """Verify the existing idle block in the hash-matched executable, not a PC guess."""
    assert image[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", image, 18)[0] == 183
    functions = [line.split(maxsplit=3) for line in symbols.splitlines()]
    matches = [p for p in functions if len(p) == 4 and p[3] == "knytos::cpu::isa::aarch64::lp::ops::lp_idle_loop"]
    assert len(matches) == 1, "missing unique idle symbol"
    address, size = map(lambda value: int(value, 16), matches[0][:2])
    phoff, = struct.unpack_from("<Q", image, 32)
    entsize, count = struct.unpack_from("<HH", image, 54)
    candidates = []
    for index in range(count):
        kind, flags, offset, virtual, _, filesz, _, _ = struct.unpack_from("<II6Q", image, phoff+index*entsize)
        if kind != 1 or not flags & 1 or not virtual <= address < address+size <= virtual+filesz:
            continue
        body = image[offset+address-virtual:offset+address-virtual+size]
        # Little-endian `msr DAIFClr,#0xf; wfi`, immediately before the IRQ ELR.
        for i in range(0, len(body)-7, 4):
            if body[i:i+8] == bytes.fromhex("ff4f03d57f2003d5"):
                candidates.append(address+i+8)
    assert len(candidates) == 1, "missing unique executable idle unmask/WFI block"
    return candidates[0]


def idle_context(rows_by_lp, timing, park, deadline, lp, pc):
    if timing["source"] != "qualified-timer-irq":
        return dict(source="unqualified-timer-irq")
    if timing["interrupted_pc"] != pc:
        return dict(source="different-interrupted-pc")
    previous = [row for row in rows_by_lp[lp] if row[1] == IDLE_WAIT and row[0] < timing["irq_tick"]]
    if not previous:
        return dict(source="missing-idle-marker")
    idle = previous[-1]
    if idle[0] < park or idle[0] >= deadline:
        return dict(source="idle-outside-park-target-interval")
    if idle[3] != timing["comparator"] or not idle[0] < idle[3] <= deadline:
        return dict(source="idle-comparator-mismatch-or-order")
    if idle[4] & 7 != 1:
        return dict(source="idle-timer-not-enabled-unmasked-future")
    if any(row[1] in (IRQ_BEGIN, IRQ_END, OTHER_IRQ_BEGIN, OTHER_IRQ_END)
           and idle[0] <= row[0] < timing["irq_tick"] for row in rows_by_lp[lp]):
        return dict(source="intervening-acknowledged-irq")
    return dict(source="qualified-idle-interval", idle_tick=idle[0], daif=idle[5],
                comparator=idle[3], control=idle[4], irq_tick=timing["irq_tick"])


def analyze(data, asid, timer_irq=False, idle_pc=None):
    total, unavailable, rows = records(data)
    # Cross-LP reservation order need not match hardware-counter order.
    rows.sort(key=lambda r: r[0])
    context = timer_context(rows) if timer_irq else None
    rows_by_lp = defaultdict(list)
    if idle_pc is not None:
        assert timer_irq and any(row[1] == IDLE_WAIT for row in rows), "idle analysis needs IRQ and idle records"
        for row in rows:
            rows_by_lp[row[2]].append(row)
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
    irq_phases, sources, interrupted_pcs = defaultdict(list), Counter(), Counter()
    idle_phases, idle_sources = defaultdict(list), Counter()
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
        sample = dict(tid=entry[3], generation=prep[4], deadline=deadline,
                      entry_tick=entry[0], timeout_ms=entry[5], counter_hz=hz)
        if timer_irq:
            timing = selection_context(context, unavailable, deadline, park[0], selection, callback[2])
            sources[timing["source"]] += 1
            sample["timer_irq"] = timing
            if timing["source"] == "qualified-timer-irq":
                irq_values = dict(target_to_irq_branch=timing["irq_tick"]-deadline,
                                  irq_branch_to_cutoff=timing["cutoff"]-timing["irq_tick"],
                                  cutoff_to_selection=selection-timing["cutoff"],
                                  target_to_selection=selection-deadline)
                for name, ticks in irq_values.items():
                    irq_phases[name].append(ticks * 1e6 / hz)
                interrupted_pcs[hex(timing["interrupted_pc"])] += 1
            if idle_pc is not None:
                idle = idle_context(rows_by_lp, timing, park[0], deadline, callback[2], idle_pc)
                idle_sources[idle["source"]] += 1
                sample["idle_wait"] = idle
                if idle["source"] == "qualified-idle-interval":
                    for name, ticks in dict(idle_marker_to_target=deadline-idle["idle_tick"],
                                            target_to_irq_branch=idle["irq_tick"]-deadline,
                                            idle_marker_to_irq_branch=idle["irq_tick"]-idle["idle_tick"]).items():
                        idle_phases[name].append(ticks * 1e6 / hz)
        accepted.append(sample)
    assert accepted, "no complete unambiguous deadline episodes"
    result = dict(total_records=total, retained_records=len(rows), unavailable_slots=unavailable,
                complete_cq_calls=len(completed), return_statuses=dict(statuses),
                rejected_episodes=dict(rejected), accepted_deadline_episodes=len(accepted),
                phases_us={k: summarize(v) for k, v in phases.items()}, episodes=accepted)
    if timer_irq:
        result["timer_irq"] = dict(selection_sources=dict(sources), phases_us={k: summarize(v) for k, v in irq_phases.items()},
                                   context_diagnostics=dict(context[3]), interrupted_pc_counts=dict(interrupted_pcs))
    if idle_pc is not None:
        result["idle_wait"] = dict(post_wfi_pc=hex(idle_pc), selection_sources=dict(idle_sources),
                                   phases_us={k: summarize(v) for k, v in idle_phases.items()})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="native runner result.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timer-irq", action="store_true", help="require and analyze timer IRQ/selection-scan context")
    parser.add_argument("--idle-wait", action="store_true", help="with --timer-irq, qualify pre-deadline idle/WFI intervals")
    args = parser.parse_args()
    if args.idle_wait and not args.timer_irq:
        parser.error("--idle-wait requires --timer-irq")
    record = json.loads(args.capture.read_text())
    metadata = record["wait_trace"]
    data = (args.capture.parent / "wait-trace.bin").read_bytes()
    assert hashlib.sha256(data).hexdigest() == metadata["sha256"]
    assert hashlib.sha256((args.capture.parent / "kernel.elf").read_bytes()).hexdigest() == metadata["kernel_sha256"]
    idle_pc = idle_post_wfi_pc((args.capture.parent / "kernel.elf").read_bytes(),
                               (args.capture.parent / "kernel.symbols").read_text()) if args.idle_wait else None
    result = analyze(data, metadata["asid"], args.timer_irq, idle_pc)
    result.update(asid=metadata["asid"], campaign_outcome=record["outcome"],
                  trigger=metadata["trigger"], service_ready=metadata["service_ready"],
                  trace_sha256=metadata["sha256"], kernel_sha256=metadata["kernel_sha256"])
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "episodes"}, indent=2))


if __name__ == "__main__":
    main()
