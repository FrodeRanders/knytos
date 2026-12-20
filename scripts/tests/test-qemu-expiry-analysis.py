#!/usr/bin/env python3
"""Synthetic protocol, epoch ownership and virtual-clock phase controls."""
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
s=importlib.util.spec_from_file_location('expiry',ROOT/'ports/erts/tests/check-qemu-expiry.py')
p=importlib.util.module_from_spec(s);s.loader.exec_module(p)
P='2026-12-20T00:00:00.000000Z '
poll=P+'knytos_main_poll epoch=1 req=400000 ms=1 bv=1000000 ev=2200000 bm=5000000 em=6200000 result=0 errno=0 flags=65536\n'
expiry=P+'knytos_vtimer_expiry epoch=1 cpu=1 cval=93750 offset=0 period=16 v=2270000 m=6270000 rv=2250000 rm=6250000 flags=0\n'
text=poll+expiry;checks=[]
r=p.analyze(text);m={n:v['mean'] for n,v in r['timeout_crossing_phases_us'].items()}
assert m['rounding']==600 and m['request_minus_remaining']==-100 and m['poll_span_overrun']==200
assert m['post_poll_to_timer_run']==50 and m['timer_run_to_callback']==20 and m['comparator_to_callback']==770
checks.append('exact-decomposition-with-signed-request-difference')
for name,bad,reason in (
    ('missing-poll',expiry,'missing-or-duplicate-poll'),
    ('missing-expiry',poll,'missing-or-duplicate-expiry-slot'),
    ('duplicate-poll',poll+poll+expiry,'missing-or-duplicate-poll'),
    ('overflow-context',text.replace('flags=65536','flags=65538'),'invalid-or-overflowed-context'),
    ('invalid-producer',text.replace('flags=65536','flags=65537'),'invalid-or-overflowed-context'),
    ('wrong-slot',text.replace('rm=6250000 flags=0','rm=6250000 flags=256'),'missing-or-duplicate-expiry-slot'),
    ('reversed-poll-clock',text.replace('ev=2200000','ev=999999'),'reversed-poll-clock'),
    ('reversed-callback-clock',text.replace('v=2270000','v=2249999'),'reversed-dispatch-clock'),
    ('wrong-conversion',text.replace('ms=1','ms=2'),'changed-timeout-conversion'),
    ('zero-period',text.replace('period=16','period=0'),'unsupported-counter-range')):
    r=p.analyze(bad);assert r['rejected'].get(reason), (name,r)
    assert not r['timeout_crossing_phases_us'];checks.append(name)
for name,bad,classification in (
    ('ready-return',text.replace('result=0','result=1'),'ready-return'),
    ('error-return',text.replace('result=0 errno=0','result=-1 errno=4'),'error-return'),
    ('zero-timeout',text.replace('req=400000 ms=1','req=0 ms=0'),'zero-timeout-return'),
    ('infinite-timeout',text.replace('req=400000 ms=1','req=-1 ms=-1'),'infinite-timeout-return')):
    r=p.analyze(bad);assert r['callback_classes']=={classification:1}
    assert not r['timeout_crossing_phases_us'];checks.append(name)
unmatched=expiry.replace('epoch=1','epoch=0').replace('rv=2250000 rm=6250000 flags=0','rv=-1 rm=-1 flags=4')
assert p.analyze(unmatched)['rejected']['unmatched-context']==1;checks.append('unknown-thread-context')
kernel=dict(episodes=[dict(tid=42,generation=7,deadline=96000,entry_tick=60000,counter_hz=62500000,
    timer_irq=dict(comparator=93750,irq_tick=150000),idle_wait=dict(source='qualified-idle-interval'))])
rows=[(63750,0xC00072,1,42,7,96000)]
r=p.analyze(text,kernel,rows);assert r['kernel_cohort']['timeout_crossing']==1
checks.append('exact-cpu-comparator-kernel-correlation')
r=p.analyze(text.replace('cpu=1','cpu=0'),kernel,rows);assert r['kernel_cohort']['matched']==0
checks.append('different-cpu-cannot-adopt-episode')
both=poll.replace('flags=65536','flags=131072')+expiry+expiry.replace('flags=0','flags=256')
r=p.analyze(both,kernel,rows);assert r['kernel_cohort']['matched']==0
checks.append('duplicate-cpu-comparator-remains-ambiguous')
for name,bad in [('partial-log',text[:-1]),('unknown-event',text.replace('knytos_main_poll','unknown_poll'))]:
    try:p.analyze(bad)
    except AssertionError:checks.append(name)
    else:raise AssertionError(name)
print(json.dumps(dict(controls=checks,passed=len(checks)),indent=2))
