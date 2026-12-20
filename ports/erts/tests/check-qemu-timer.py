#!/usr/bin/env python3
"""Correlate optional QEMU log events without equating host and guest clocks."""
import argparse
import calendar
from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import time

PREFIX = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\.(\d{6})Z ([a-z0-9_]+) (.*)")
FORMATS = {
    "arm_gt_cval_write": r"gt_cval_write: timer (\d+) value 0x([0-9a-f]+)",
    "arm_gt_tval_write": r"gt_tval_write: timer (\d+) value 0x([0-9a-f]+)",
    "arm_gt_cntvoff_write": r"gt_cntvoff_write: value 0x([0-9a-f]+)",
    "arm_gt_cntpoff_write": r"gt_cntpoff_write: value 0x([0-9a-f]+)",
    "arm_gt_recalc": r"gt recalc: timer (\d+) next tick 0x([0-9a-f]+)",
    "arm_gt_update_irq": r"gt_update_irq: timer (\d+) irqstate ([01])",
    "gicv3_redist_set_irq": r"GICv3 redistributor 0x([0-9a-f]+) interrupt (\d+) level changed to ([01])",
    "gicv3_icc_iar1_read": r"GICv3 ICC_IAR1 read cpu 0x([0-9a-f]+) value 0x([0-9a-f]+)",
}


def parse(text):
    rows, seconds, last = [], {}, 0
    assert not text or text.endswith("\n"), "partial host trace line"
    for line in text.splitlines():
        match = PREFIX.fullmatch(line)
        assert match and match[3] in FORMATS, "unsupported host trace grammar"
        if match[1] not in seconds:
            seconds[match[1]] = calendar.timegm(time.strptime(match[1],"%Y-%m-%dT%H:%M:%S"))
        ns = seconds[match[1]]*1000000000+int(match[2])*1000
        assert ns >= last, "reversed host log timestamp"
        last = ns
        body = re.fullmatch(FORMATS[match[3]], match[4])
        assert body, "unsupported event payload"
        name, fields = match[3], body.groups()
        if name.startswith("arm_gt_"):
            if name in ("arm_gt_cntvoff_write", "arm_gt_cntpoff_write"):
                values = (int(fields[0],16),)
            else:
                values = (int(fields[0]), int(fields[1], 10 if name == "arm_gt_update_irq" else 16))
        elif name == "gicv3_redist_set_irq":
            values = (int(fields[0],16), int(fields[1]), int(fields[2]))
        else:
            values = tuple(int(value,16) for value in fields)
        rows.append(dict(ns=ns, event=name, values=values))
    return rows


def gic_pairs(rows):
    # The installed prefix has UTC microseconds and no host-thread identifier.
    # Preserve file order and reject reversals instead of repairing by sorting.
    levels, pending, pairs, rejected = {}, {}, [], Counter()
    for row in rows:
        if row["event"] == "gicv3_redist_set_irq":
            cpu, irq, level = row["values"]
            if irq != 27:
                continue
            old = levels.get(cpu)
            levels[cpu] = level
            if not level:
                pending.pop(cpu, None)
            elif old == 0:
                pending[cpu] = row
            elif old is None:
                rejected["unobserved-initial-level"] += 1
        elif row["event"] == "gicv3_icc_iar1_read":
            cpu, irq = row["values"]
            if irq != 27:
                continue
            rise = pending.pop(cpu, None)
            if rise is None or levels.get(cpu) != 1:
                rejected["ack-without-one-observed-rise"] += 1
                continue
            assert row["ns"]+1000 >= rise["ns"], "host GIC causal clock reversal"
            pairs.append(dict(cpu=cpu, rise_ns=rise["ns"], ack_ns=row["ns"]))
    return pairs, dict(rejected)


def bracket(anchors):
    assert anchors, "no unique comparator-write anchors"
    low = max(a["host_ns"]-a["armed_ns"]-a["counter_quantum_ns"] for a in anchors)
    high = min(a["host_ns"]+1000-a["park_ns"] for a in anchors)
    assert low <= high, "inconsistent host/guest constant-offset brackets"
    return low, high


def summarize(values):
    values = sorted(values)
    return dict(count=len(values), mean=round(sum(values)/len(values),3),
                p50=round(values[(len(values)-1)//2],3),
                p95=round(values[(len(values)-1)*95//100],3), max=round(values[-1],3))


def analyze(host_text, kernel, kernel_rows):
    rows = parse(host_text)
    counts = Counter(row["event"] for row in rows)
    assert not any(counts[name] for name in ("arm_gt_tval_write", "arm_gt_cntvoff_write", "arm_gt_cntpoff_write")), "unsupported timer/offset mutation"
    pairs, pair_rejections = gic_pairs(rows)
    writes = defaultdict(list)
    for row in rows:
        if row["event"] == "arm_gt_cval_write":
            writes[row["values"][1]].append(row)
    candidates, anchors, exclusions = [], [], Counter()
    for episode in kernel["episodes"]:
        if episode.get("idle_wait",{}).get("source") != "qualified-idle-interval":
            continue
        timing, idle = episode["timer_irq"], episode["idle_wait"]
        parks = [r for r in kernel_rows if r[1] == 0xC00072 and r[3:] == (
            episode["tid"],episode["generation"],episode["deadline"]) and r[0] >= episode["entry_tick"]]
        if len(parks) != 1:
            exclusions["ambiguous-park"] += 1;continue
        park = parks[0]
        comparator = timing["comparator"]
        group = sorted((r for r in kernel_rows if r[1] == 0xC00032 and r[3] == comparator), key=lambda r:r[0])
        armed = [r for r in group if park[0] <= r[0] <= idle["idle_tick"]]
        if (not armed or len(writes[comparator]) != len(group) or {r[2] for r in group} != {park[2]}
                or not all(r[0] < comparator for r in group) or len({r[0] for r in group}) != len(group)):
            exclusions["incomplete-or-ambiguous-comparator-group"] += 1;continue
        hz = episode["counter_hz"]
        assert hz and 1000000000 % hz == 0, "nonintegral captured counter period"
        period = 1000000000//hz
        ordinal = group.index(armed[0])
        write = writes[comparator][ordinal]
        anchor = dict(host_ns=write["ns"], park_ns=park[0]*period, armed_ns=armed[0][0]*period,
                      cpu=park[2], comparator=comparator, timer_index=write["values"][0],
                      group_size=len(group), ordinal=ordinal,counter_quantum_ns=period)
        anchors.append(anchor)
        candidates.append((episode,park[2],period))
    result = dict(host_events=dict(counts), gic_pairs=len(pairs), gic_rejections=pair_rejections,
                  programming_group_anchors=len(anchors), exclusions=dict(exclusions), anchors=anchors,
                  host_raise_to_iar_us=summarize([max(0,p["ack_ns"]-p["rise_ns"])/1000 for p in pairs]) if pairs else None)
    try:
        low, high = bracket(anchors)
    except AssertionError as error:
        result["clock_alignment"] = dict(qualified=False,reason=str(error))
        return result
    matched = []
    for episode,cpu,period in candidates:
        timing,idle = episode["timer_irq"],episode["idle_wait"]
        matching = [p for p in pairs if p["cpu"] == cpu and
                    idle["idle_tick"]*period+low <= p["rise_ns"]+1000 and
                    p["ack_ns"] <= timing["irq_tick"]*period+period+high]
        if len(matching) != 1:
            exclusions["ambiguous-or-missing-gic-pair"] += 1;continue
        pair = matching[0]
        matched.append((episode,cpu,period,pair))
    if matched:
        low = max(low,max(pair["ack_ns"]-(episode["timer_irq"]["irq_tick"]*period+period) for episode,cpu,period,pair in matched))
    if low > high:
        result["clock_alignment"] = dict(qualified=False,reason="IAR/guest-IRQ constraints contradict programming brackets")
        return result
    result["clock_alignment"] = dict(qualified=True,offset_low_ns=low,offset_high_ns=high,
                                      width_ns=high-low,host_timestamp_quantum_ns=1000,
                                      guest_counter_quanta_ns=sorted({a['counter_quantum_ns'] for a in anchors}))
    phases, accepted = defaultdict(list), []
    for episode,cpu,period,pair in matched:
        timing=episode["timer_irq"]
        target = episode["deadline"]*period
        intervals = dict(target_to_gic_raise=(pair["rise_ns"]-(target+high),pair["rise_ns"]+1000-(target+low)),
                         comparator_to_gic_raise=(pair["rise_ns"]-(timing["comparator"]*period+high),pair["rise_ns"]+1000-(timing["comparator"]*period+low)),
                         gic_raise_to_iar=(max(0,pair["ack_ns"]-pair["rise_ns"]-1000),pair["ack_ns"]+1000-pair["rise_ns"]),
                         iar_to_guest_irq=(max(0,timing["irq_tick"]*period+low-(pair["ack_ns"]+1000)),timing["irq_tick"]*period+period+high-pair["ack_ns"]))
        # A timer for an earlier comparator may legitimately raise before this
        # selected wait's target. Test causality against the actual comparator.
        if any(hi < 0 for name,(lo,hi) in intervals.items() if name != "target_to_gic_raise"):
            result["clock_alignment"].update(qualified=False,reason="GIC/IRQ causal ordering contradicts clock model")
            return result
        for name,(lo,hi) in intervals.items():
            phases[name+"_low"].append(lo/1000);phases[name+"_high"].append(hi/1000)
        accepted.append(dict(tid=episode["tid"],generation=episode["generation"],deadline=episode["deadline"],**pair))
    result.update(matched_episodes=len(accepted), phases_us={k:summarize(v) for k,v in phases.items()},
                  matched=accepted,exclusions=dict(exclusions))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture",type=Path)
    parser.add_argument("--kernel-analysis",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args();record=json.loads(args.capture.read_text());meta=record["qemu_timer_trace"]
    assert meta["state"] == "disabled" and not meta["threshold_exceeded"], "host capture not complete"
    text=(args.capture.parent/meta["log_file"]).read_bytes()
    assert len(text)==meta["log_bytes"] and hashlib.sha256(text).hexdigest()==meta["log_sha256"]
    kernel=json.loads(args.kernel_analysis.read_text())
    assert kernel["trace_sha256"]==record["wait_trace"]["sha256"] and kernel["kernel_sha256"]==record["kernel_sha256"]
    source=Path(__file__).with_name("check-wait-trace.py");spec=importlib.util.spec_from_file_location("kernel_trace",source)
    probe=importlib.util.module_from_spec(spec);spec.loader.exec_module(probe)
    raw=(args.capture.parent/"wait-trace.bin").read_bytes()
    assert hashlib.sha256(raw).hexdigest()==kernel["trace_sha256"]
    _,unavailable,rows=probe.records(raw);assert not unavailable
    image=(args.capture.parent/"kernel.elf").read_bytes()
    assert hashlib.sha256(image).hexdigest()==record["kernel_sha256"]
    pc=probe.idle_post_wfi_pc(image,(args.capture.parent/"kernel.symbols").read_text())
    verified=json.loads(json.dumps(probe.analyze(raw,record["wait_trace"]["asid"],True,pc)))
    assert all(kernel[k]==value for k,value in verified.items()), "kernel analysis does not reproduce raw trace"
    cpus={c["cpu-index"] for c in meta["cpus"]}
    assert all(row["values"][0] in cpus for row in parse(text.decode()) if row["event"].startswith('gicv3_')), "unknown GIC CPU"
    result=analyze(text.decode(),kernel,rows)
    result.update(campaign_outcome=record["outcome"],host_trace_sha256=meta["log_sha256"],kernel_trace_sha256=kernel["trace_sha256"])
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('anchors','matched')},indent=2))


if __name__ == "__main__":
    main()
