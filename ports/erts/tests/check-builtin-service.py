#!/usr/bin/env python3
"""Correlate erl_init, static builtin work and native process-local cleanup."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

LOG = re.compile(r"\[\+\s+[0-9.]+\] \[EL0 LOG\] lp=(\d+) asid=(\d+) (.*)")
PID = r"(<\d+\.\d+\.\d+>)"


def verify(text,asid,schedulers):
    native,workers,markers = {},{},Counter()
    first,roots = [],[]
    phases = {name:[] for name in ['first','static','root','erl_init','boot','ready']}
    ready = ("[log level=INFO id=erts.stdout] builtin_service ready "
             f"workers=32 bytes=524288 zip=32 buffers=32 schedulers={schedulers}")
    for index,line in enumerate(text.splitlines()):
        match = LOG.fullmatch(line)
        if not match or int(match[2]) != asid:
            continue
        lp,body = int(match[1]),match[3]
        released = re.fullmatch(r"\[log level=INFO id=erts.process\] "
                                r"BEAM process resources released pid="+PID,body)
        if released:
            native.setdefault(released[1],[]).append(index)
        role = re.fullmatch(r"\{builtin_cleanup,(\d+),"+PID+r"\}",body)
        if role:
            n,pid = int(role[1]),role[2]
            assert n not in workers,(n,pid)
            workers[n] = (pid,index)
        marker = re.fullmatch(r"\[log level=INFO id=erts.smp\] normal_scheduler=(\d+)",body)
        if marker:
            markers[int(marker[1]),lp] += 1
        entry = re.fullmatch(r"\[log level=INFO id=erts.boot\] BEAM first process pid="+PID+r" module=init",body)
        if entry:
            first.append(entry[1]);phases['first'].append(index)
        root = re.fullmatch(r"\{knytos_beam_init_root,"+PID+","+PID+r"\}",body)
        if root:
            roots.append((root[1],root[2]));phases['root'].append(index)
        if body == '{knytos_beam_static_nifs,[zlib,erl_tracer,prim_buffer]}':
            phases['static'].append(index)
        if body == '{knytos_beam_erl_init,started}':
            phases['erl_init'].append(index)
        if body == '{knytos_beam_boot_file,"/capsule/releases/1/start.boot",{"Knytos native application","1"}}':
            phases['boot'].append(index)
        if body == ready:
            phases['ready'].append(index)
    assert all(len(indices)==1 for indices in phases.values()),phases
    assert phases['first'][0] < phases['static'][0] < phases['root'][0] < phases['erl_init'][0] < phases['ready'][0] < phases['boot'][0],phases
    assert first[0] == roots[0][0] != roots[0][1],(first,roots)
    assert set(workers) == set(range(1,33)),workers
    assert len({pid for pid,_ in workers.values()})==32,workers
    for n,(pid,index) in workers.items():
        assert len(native.get(pid,[]))==1,(n,pid,native.get(pid))
        assert phases['erl_init'][0] < native[pid][0] < index < phases['ready'][0],(n,pid)
    assert markers == (Counter({(1,1):1,(2,0):1}) if schedulers==2 else Counter()),markers
    return dict(asid=asid,normal_schedulers=schedulers,workers=32,bytes_checked=524288,
                init=dict(pid=first[0],observer=roots[0][1],is_first_process=True),
                compression_roundtrips=32,private_buffers=32,
                process_local_cleanup={str(n):pid for n,(pid,_) in workers.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--build-manifest',type=Path,required=True)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    record = json.loads(args.run.read_text());manifest = json.loads(args.build_manifest.read_text())
    execution = record['erts_boot_probe'];service = execution['service']
    assert record['outcome']=='passed'
    assert hashlib.sha256(args.build_manifest.read_bytes()).hexdigest()==execution['build_manifest_sha256']
    assert manifest['unsigned_elf_sha256']==execution['unsigned_elf_sha256']
    assert manifest['init_is_first_process'] is True
    assert manifest['erl_init_entry'] and manifest['static_nifs']==['zlib','erl_tracer','prim_buffer']
    assert service['application']=='builtin_service'
    assert service['retirement']['forced'] and not service['retirement']['acknowledged']
    text = (args.run.parent/'serial.txt').read_text();asid = service['asid']
    schedulers = manifest['normal_schedulers'];assert schedulers in (1,2)
    result = verify(text,asid,schedulers)
    assert result['init']==service['init']
    lines = text.splitlines(keepends=True);pid = result['process_local_cleanup']['1']
    controls = {
        'wrong-first-pid': text.replace('BEAM first process pid='+result['init']['pid'],
                                        'BEAM first process pid=<0.999.0>',1),
        'observer-is-init': text.replace('{knytos_beam_init_root,'+result['init']['pid']+','+result['init']['observer']+'}',
                                        '{knytos_beam_init_root,'+result['init']['pid']+','+result['init']['pid']+'}',1),
        'missing-init-root': text.replace('{knytos_beam_init_root,','{missing_init_root,',1),
        'missing-native-cleanup': ''.join(l for l in lines if f'asid={asid} ' not in l or
            f'BEAM process resources released pid={pid}' not in l),
        'wrong-worker-pid': text.replace('{builtin_cleanup,1,'+pid+'}',
                                         '{builtin_cleanup,1,<0.999.0>}',1),
        'duplicate-worker': text.replace('{builtin_cleanup,2,','{builtin_cleanup,1,',1),
        'missing-static-startup': text.replace('{knytos_beam_static_nifs,','{missing_static_nifs,',1),
        'missing-readiness': text.replace('builtin_service ready workers=32','missing_ready workers=32',1),
    }
    if schedulers==2:
        controls['both-normal-markers-on-lp1'] = re.sub(
            r'lp=0 asid='+str(asid)+r' (\[log level=INFO id=erts.smp\] normal_scheduler=2)',
            'lp=1 asid='+str(asid)+r' \1',text,count=1)
    for name,corrupted in controls.items():
        try:
            verify(corrupted,asid,schedulers)
        except AssertionError:
            continue
        raise AssertionError('unsafe checker control accepted: '+name)
    result['unsafe_checker_controls_rejected'] = list(controls)
    encoded = json.dumps(result,indent=2)+'\n'
    if args.output:args.output.write_text(encoded)
    print(encoded,end='')


if __name__=='__main__':main()
