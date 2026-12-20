#!/usr/bin/env python3
"""Analyze explicit same-thread poll/virtual-timer epochs from the diagnostic build."""
import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path
import re

PREFIX=re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z (knytos_main_poll|knytos_vtimer_expiry) (.*)')
POLL=re.compile(r'epoch=(\d+) req=(-?\d+) ms=(-?\d+) bv=(-?\d+) ev=(-?\d+) bm=(-?\d+) em=(-?\d+) result=(-?\d+) errno=(\d+) flags=(\d+)')
EXPIRY=re.compile(r'epoch=(\d+) cpu=(\d+) cval=(\d+) offset=(\d+) period=(\d+) v=(-?\d+) m=(-?\d+) rv=(-?\d+) rm=(-?\d+) flags=(\d+)')

def summary(values):
    values=sorted(values)
    return dict(count=len(values),mean=round(sum(values)/len(values),3),p50=round(values[(len(values)-1)//2],3),
                p95=round(values[(len(values)-1)*95//100],3),min=round(values[0],3),max=round(values[-1],3))

def parse(text):
    assert text.endswith('\n'),'empty or partial diagnostic log'
    polls=defaultdict(list);expiries=defaultdict(list)
    for line in text.splitlines():
        h=PREFIX.fullmatch(line);assert h,'unsupported probe log prefix'
        regex,names,dest=(POLL,('epoch','request','ms','bv','ev','bm','em','result','error','flags'),polls) if h[1]=='knytos_main_poll' else (
            EXPIRY,('epoch','cpu','cval','offset','period','v','m','rv','rm','flags'),expiries)
        m=regex.fullmatch(h[2]);assert m,'unsupported probe event payload'
        r=dict(zip(names,map(int,m.groups())))
        dest[r['epoch']].append(r)
    return polls,expiries

def analyze(text,kernel=None,kernel_rows=None):
    polls,expiries=parse(text);rejected=Counter();classes=Counter();phases=defaultdict(list)
    complete=[];valid_expiries=[];observations=[]
    for epoch in sorted(set(polls)|set(expiries)):
        ps,es=polls[epoch],expiries[epoch]
        if not epoch:
            rejected['unmatched-context']+=len(es)+len(ps);continue
        if len(ps)!=1:
            rejected['missing-or-duplicate-poll']+=1;continue
        p=ps[0];count=p['flags']>>16
        if count>16 or p['flags']&0xffff:
            rejected['invalid-or-overflowed-context']+=1;continue
        if len(es)!=count or sorted(e['flags']>>8 for e in es)!=list(range(count)):
            rejected['missing-or-duplicate-expiry-slot']+=1;continue
        if any(e['flags']&255 or e['flags']>>16 for e in es):
            rejected['invalid-expiry-flags']+=1;continue
        if not (0<=p['bv']<=p['ev'] and 0<=p['bm']<=p['em']):
            rejected['reversed-poll-clock']+=1;continue
        if p['request']>0:
            expected=min((p['request']+999999)//1000000,2147483647)
        else:expected=-1 if p['request']<0 else 0
        if p['ms']!=expected:
            rejected['changed-timeout-conversion']+=1;continue
        if p['error'] and p['result']>=0:
            rejected['error-on-successful-return']+=1;continue
        if any(not (p['ev']<=e['rv']<=e['v'] and p['em']<=e['rm']<=e['m']) for e in es):
            rejected['reversed-dispatch-clock']+=1;continue
        complete.append(epoch)
        for e in es:
            if not e['period'] or e['cval']+e['offset']>(9223372036854775807//e['period']):
                rejected['unsupported-counter-range']+=1;continue
            due=(e['cval']+e['offset'])*e['period']
            if e['v']<due:
                rejected['callback-before-comparator']+=1;continue
            item=dict(**e,due=due,poll=p)
            valid_expiries.append(item)
            if p['result']<0:kind='error-return'
            elif p['result']>0:kind='ready-return'
            elif p['request']<0:kind='infinite-timeout-return'
            elif not p['request']:kind='zero-timeout-return'
            elif due<p['bv']:kind='already-due-before-poll'
            elif due>p['ev']:kind='due-after-poll-return'
            else:kind='deadline-crossed-in-positive-timeout'
            classes[kind]+=1
            if kind!='deadline-crossed-in-positive-timeout':continue
            rounded=p['ms']*1000000
            values=dict(rounding=rounded-p['request'],request_minus_remaining=p['request']-(due-p['bv']),
                poll_span_overrun=p['ev']-p['bv']-rounded,post_poll_to_timer_run=e['rv']-p['ev'],
                timer_run_to_callback=e['v']-e['rv'],comparator_to_callback=e['v']-due,
                monotonic_poll_overrun=p['em']-p['bm']-rounded)
            assert sum(values[n] for n in ('rounding','request_minus_remaining','poll_span_overrun',
                'post_poll_to_timer_run','timer_run_to_callback'))==values['comparator_to_callback']
            for name,value in values.items():phases[name].append(value/1000)
            observations.append(dict(epoch=epoch,cpu=e['cpu'],cval=e['cval'],due_virtual_ns=due,
                                     components_ns=values))
    result=dict(poll_records=sum(map(len,polls.values())),expiry_records=sum(map(len,expiries.values())),
        complete_epochs=len(complete),rejected=dict(rejected),callback_classes=dict(classes),
        timeout_crossing_phases_us={n:summary(v) for n,v in phases.items()},observations=observations,
        all_complete_callback_lateness_us=summary([(e['v']-e['due'])/1000 for e in valid_expiries]) if valid_expiries else None)
    if kernel is not None:
        matched=[];excluded=Counter();by_identity=defaultdict(list)
        for e in valid_expiries:by_identity[e['cpu'],e['cval']].append(e)
        crossing={(o['epoch'],o['cpu'],o['cval']):o for o in observations}
        for episode in kernel['episodes']:
            if episode.get('idle_wait',{}).get('source')!='qualified-idle-interval':continue
            timing=episode['timer_irq'];candidates=[r for r in kernel_rows if r[1]==0xC00072 and
                r[3:]==(episode['tid'],episode['generation'],episode['deadline']) and r[0]>=episode['entry_tick']]
            if len(candidates)!=1:
                excluded['ambiguous-park']+=1;continue
            cpu=candidates[0][2];es=by_identity[cpu,timing['comparator']]
            if len(es)!=1:
                excluded['missing-or-ambiguous-cpu-comparator']+=1;continue
            e=es[0]
            if 1000000000%episode['counter_hz'] or e['period']!=1000000000//episode['counter_hz']:
                excluded['counter-period-mismatch']+=1;continue
            if e['v']//e['period']-e['offset']>timing['irq_tick']+1:
                excluded['callback-after-guest-irq']+=1;continue
            o=crossing.get((e['epoch'],cpu,e['cval']))
            matched.append(dict(tid=episode['tid'],generation=episode['generation'],cpu=cpu,
                epoch=e['epoch'],cval=e['cval'],comparator_to_callback_ns=e['v']-e['due'],
                wait_target_to_callback_ns=e['v']-(episode['deadline']+e['offset'])*e['period'],
                timeout_crossing=bool(o),components_ns=o['components_ns'] if o else None))
        selected=[m for m in matched if m['timeout_crossing']]
        result['kernel_cohort']=dict(matched=len(matched),timeout_crossing=len(selected),excluded=dict(excluded),
            comparator_to_callback_us=summary([m['comparator_to_callback_ns']/1000 for m in matched]) if matched else None,
            crossing_phases_us={name:summary([m['components_ns'][name]/1000 for m in selected])
                for name in selected[0]['components_ns']} if selected else {},episodes=matched)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path)
    p.add_argument('--kernel-analysis',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();record=json.loads(a.capture.read_text());meta=record['qemu_timer_trace'];build=record['qemu_build']
    assert build['diagnostic'] is True and build['probe_protocol']=='knytos.qemu-expiry.v1' and build['poll_backend']=='g_poll-ms'
    assert meta['state']=='disabled' and not meta['threshold_exceeded']
    assert meta['events']==['knytos_main_poll','knytos_vtimer_expiry']
    raw=(a.capture.parent/meta['log_file']).read_bytes()
    assert len(raw)==meta['log_bytes'] and hashlib.sha256(raw).hexdigest()==meta['log_sha256']
    k=json.loads(a.kernel_analysis.read_text());image=(a.capture.parent/'kernel.elf').read_bytes()
    assert hashlib.sha256(image).hexdigest()==record['kernel_sha256']==k['kernel_sha256']
    src=Path(__file__).with_name('check-wait-trace.py');s=importlib.util.spec_from_file_location('kernel_probe',src)
    probe=importlib.util.module_from_spec(s);s.loader.exec_module(probe)
    ring=(a.capture.parent/'wait-trace.bin').read_bytes()
    assert hashlib.sha256(ring).hexdigest()==record['wait_trace']['sha256']==k['trace_sha256']
    pc=probe.idle_post_wfi_pc(image,(a.capture.parent/'kernel.symbols').read_text())
    verified=json.loads(json.dumps(probe.analyze(ring,record['wait_trace']['asid'],True,pc)))
    assert all(k[key]==value for key,value in verified.items())
    _,missing,rows=probe.records(ring);assert not missing
    result=analyze(raw.decode(),k,rows)
    result.update(campaign_outcome=record['outcome'],host_trace_sha256=meta['log_sha256'],kernel_trace_sha256=k['trace_sha256'])
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({key:value for key,value in result.items() if key not in ('observations','kernel_cohort')},indent=2))
    if 'kernel_cohort' in result:print(json.dumps({key:value for key,value in result['kernel_cohort'].items() if key!='episodes'},indent=2))

if __name__=='__main__':main()
