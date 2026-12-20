#!/usr/bin/env python3
"""Synthetic host-clock, exact-comparator and CPU/edge correlation controls."""
import importlib.util
import json
from pathlib import Path
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[2]
s=importlib.util.spec_from_file_location('qemu_probe',ROOT/'ports/erts/tests/check-qemu-timer.py')
p=importlib.util.module_from_spec(s);s.loader.exec_module(p)


def line(ns,event,body):
    stamp=datetime.fromtimestamp(ns//1000000000,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    return f'{stamp}.{ns%1000000000//1000:06d}Z {event} {body}\n'


def sample(extra=''):
    # One tick is 16ns. Host time = guest time + 1 second.
    text=line(1000016000,'arm_gt_cval_write','gt_cval_write: timer 1 value 0x7d0')
    text+=line(1000017000,'gicv3_redist_set_irq','GICv3 redistributor 0x1 interrupt 27 level changed to 0')
    text+=extra
    text+=line(1000040000,'gicv3_redist_set_irq','GICv3 redistributor 0x1 interrupt 27 level changed to 1')
    text+=line(1000044000,'gicv3_icc_iar1_read','GICv3 ICC_IAR1 read cpu 0x1 value 0x1b')
    episode=dict(tid=42,generation=7,deadline=2000,entry_tick=800,counter_hz=62500000,
        timer_irq=dict(comparator=2000,irq_tick=2900),idle_wait=dict(source='qualified-idle-interval',idle_tick=1300))
    kernel=dict(episodes=[episode])
    rows=[(900,0xC00072,1,42,7,2000),(1200,0xC00032,1,2000,1,0)]
    return text,kernel,rows


checks=[]
text,kernel,rows=sample();result=p.analyze(text,kernel,rows)
assert result['clock_alignment']['qualified'] and result['matched_episodes']==1
assert result['host_raise_to_iar_us']['mean']==4
assert result['phases_us']['target_to_gic_raise_low']['mean'] <= 8 <= result['phases_us']['target_to_gic_raise_high']['mean']
checks.append('exact-clock-bracket-and-gic-phases')
for name,bad in [('partial-line',text[:-1]),('reversed-thread-clock',text+line(999999000,'arm_gt_update_irq','gt_update_irq: timer 1 irqstate 0')),
                 ('unknown-event',line(1,'unknown','payload')),('wrong-payload',line(1,'arm_gt_cval_write','wrong'))]:
    try:p.parse(bad)
    except AssertionError:checks.append(name)
    else:raise AssertionError(name)
assert len(p.gic_pairs(p.parse(text.replace('redistributor 0x1','redistributor 0x0')))[0])==0
checks.append('cross-cpu-edge-rejected')
assert len(p.gic_pairs(p.parse(text.splitlines(True)[0]+''.join(text.splitlines(True)[2:])))[0])==0
checks.append('unknown-initial-level-rejected')
duplicate=line(1000018000,'arm_gt_cval_write','gt_cval_write: timer 1 value 0x7d0')
r=p.analyze(*sample(duplicate));assert not r['clock_alignment']['qualified'] and not r['programming_group_anchors']
checks.append('incomplete-repeated-comparator-unassigned')
text,kernel,rows=sample(duplicate)
rows.append((1250,0xC00032,1,2000,1,0))
r=p.analyze(text,kernel,rows);assert r['clock_alignment']['qualified'] and r['matched_episodes']==1
assert r['anchors'][0]['group_size']==2 and r['anchors'][0]['ordinal']==0
checks.append('complete-ordered-programming-group')
for name,bad in [('cross-lp-group',rows[:-1]+[(1250,0xC00032,0,2000,1,0)]),
                 ('post-deadline-group',rows[:-1]+[(2001,0xC00032,1,2000,1,0)]),
                 ('repeated-timestamp-group',rows[:-1]+[(1200,0xC00032,1,2000,1,0)])]:
    r=p.analyze(text,kernel,bad);assert not r['clock_alignment']['qualified'];checks.append(name)
text,kernel,rows=sample();kernel['episodes'][0]['deadline']=2750
rows[0]=(900,0xC00072,1,42,7,2750)
r=p.analyze(text,kernel,rows);assert r['clock_alignment']['qualified'] and r['matched_episodes']==1
assert r['phases_us']['target_to_gic_raise_high']['mean']<0
assert r['phases_us']['comparator_to_gic_raise_high']['mean']>0
checks.append('earlier-comparator-can-raise-before-selected-wait-target')
text,kernel,rows=sample()
r=p.analyze(text.replace('.000040Z','.000028Z'),kernel,rows)
assert not r['clock_alignment']['qualified'] and 'phases_us' not in r
checks.append('causal-contradiction-rejects-entire-clock-model')
other=line(1000018000,'gicv3_redist_set_irq','GICv3 redistributor 0x0 interrupt 27 level changed to 0')
r=p.analyze(*sample(other));assert r['matched_episodes']==1
checks.append('independent-cpu-event-does-not-reassign')
try:p.bracket([dict(host_ns=100000,armed_ns=0,park_ns=0,counter_quantum_ns=16),dict(host_ns=200000,armed_ns=0,park_ns=0,counter_quantum_ns=16)])
except AssertionError:checks.append('inconsistent-clock-brackets-rejected')
else:raise AssertionError('clock bracket')
assert p.bracket([dict(host_ns=1000,armed_ns=2000,park_ns=500,counter_quantum_ns=16)]) == (-1016,1500)
checks.append('counter-and-host-timestamp-quantization')
extra=line(1000018000,'arm_gt_cntvoff_write','gt_cntvoff_write: value 0x1')
try:p.analyze(*sample(extra))
except AssertionError:checks.append('offset-mutation-rejected')
else:raise AssertionError('offset mutation')
print(json.dumps(dict(controls=checks,passed=len(checks)),indent=2))
