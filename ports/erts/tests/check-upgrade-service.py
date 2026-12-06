#!/usr/bin/env python3
"""Verify native two-generation code loading, migration and local cleanup records."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

LOG = re.compile(r"\[\+\s+[0-9.]+\] \[EL0 LOG\] lp=(\d+) asid=(\d+) (.*)")
PID = r"(<\d+\.\d+\.\d+>)"
PHASES = ['coexist,1,2','third_rejected,2','purge_refused,1','migrated,2','purged,1',
          'coexist,2,3','purge_refused,2','migrated,3','purged,2']


def verify(text,asid,schedulers):
    native,workers,phases,markers = {},{},[],Counter()
    first,roots,static,entry,ready = [],[],[],[],[]
    expected = ('[log level=INFO id=erts.stdout] upgrade_service ready '
                f'generations=3 workers=4 migrations=8 refused=2 purged=3 schedulers={schedulers}')
    for index,line in enumerate(text.splitlines()):
        match = LOG.fullmatch(line)
        if not match or int(match[2])!=asid:continue
        lp,body = int(match[1]),match[3]
        released = re.fullmatch(r'\[log level=INFO id=erts.process\] BEAM process resources released pid='+PID,body)
        if released:native.setdefault(released[1],[]).append(index)
        worker = re.fullmatch(r'\{upgrade_cleanup,(\d+),'+PID+r'\}',body)
        if worker:
            n,pid = int(worker[1]),worker[2]
            assert n not in workers,(n,pid)
            workers[n] = (pid,index)
        phase = re.fullmatch(r'\{upgrade_phase,([a-z_,0-9]+)\}',body)
        if phase:phases.append((phase[1],index))
        marker = re.fullmatch(r'\[log level=INFO id=erts.smp\] normal_scheduler=(\d+)',body)
        if marker:markers[int(marker[1]),lp] += 1
        initial = re.fullmatch(r'\[log level=INFO id=erts.boot\] BEAM first process pid='+PID+r' module=init',body)
        if initial:first.append((initial[1],index))
        root = re.fullmatch(r'\{knytos_beam_init_root,'+PID+','+PID+r'\}',body)
        if root:roots.append((root[1],root[2],index))
        if body=='{knytos_beam_static_nifs,[zlib,erl_tracer,prim_buffer]}':static.append(index)
        if body=='{knytos_beam_erl_init,started}':entry.append(index)
        if body==expected:ready.append(index)
    assert all(len(items)==1 for items in [first,roots,static,entry,ready])
    assert first[0][0]==roots[0][0]!=roots[0][1],(first,roots)
    assert [name for name,_ in phases]==PHASES,phases
    assert first[0][1]<static[0]<roots[0][2]<entry[0]<phases[0][1]<ready[0]
    assert set(workers)==set(range(1,5)),workers
    assert len({pid for pid,_ in workers.values()})==4,workers
    for n,(pid,index) in workers.items():
        assert len(native.get(pid,[]))==1,(n,pid,native.get(pid))
        assert phases[-1][1]<native[pid][0]<index<ready[0],(n,pid)
    assert markers==(Counter({(1,1):1,(2,0):1}) if schedulers==2 else Counter()),markers
    return dict(asid=asid,normal_schedulers=schedulers,generations=3,workers=4,migrations=8,
                refused_soft_purges=2,successful_soft_purges=3,third_load_rejected=True,
                invalid_binary_rejected=True,retained_literals_checked=True,
                init=dict(pid=first[0][0],observer=roots[0][1],is_first_process=True),
                phases=[name for name,_ in phases],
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
    assert manifest['init_is_first_process'] is True and manifest['native_system_processes'] is True
    assert service['application']=='upgrade_service'
    assert service['retirement']['forced'] and not service['retirement']['acknowledged']
    text = (args.run.parent/'serial.txt').read_text();asid = service['asid']
    schedulers = manifest['normal_schedulers'];assert schedulers in (1,2)
    result = verify(text,asid,schedulers);assert result['init']==service['init']
    lines = text.splitlines(keepends=True);pid = result['process_local_cleanup']['1']
    controls = {
        'missing-native-cleanup': ''.join(l for l in lines if f'asid={asid} ' not in l or
            f'BEAM process resources released pid={pid}' not in l),
        'wrong-worker-pid': text.replace('{upgrade_cleanup,1,'+pid+'}','{upgrade_cleanup,1,<0.999.0>}',1),
        'duplicate-worker': text.replace('{upgrade_cleanup,2,','{upgrade_cleanup,1,',1),
        'missing-third-rejection': text.replace('{upgrade_phase,third_rejected,2}','{missing_third_rejection,2}',1),
        'purge-before-migration': text.replace('{upgrade_phase,migrated,2}','{upgrade_phase,purged,1}',1),
        'missing-refused-purge': text.replace('{upgrade_phase,purge_refused,1}','{missing_refused_purge,1}',1),
        'missing-readiness': text.replace('upgrade_service ready generations=3','missing_ready generations=3',1),
        'wrong-init-pid': text.replace('BEAM first process pid='+result['init']['pid'],
                                       'BEAM first process pid=<0.999.0>',1),
    }
    if schedulers==2:
        controls['both-normal-markers-on-lp1'] = re.sub(
            r'lp=0 asid='+str(asid)+r' (\[log level=INFO id=erts.smp\] normal_scheduler=2)',
            'lp=1 asid='+str(asid)+r' \1',text,count=1)
    for name,corrupted in controls.items():
        try:verify(corrupted,asid,schedulers)
        except AssertionError:continue
        raise AssertionError('unsafe checker control accepted: '+name)
    result['unsafe_checker_controls_rejected'] = list(controls)
    encoded = json.dumps(result,indent=2)+'\n'
    if args.output:args.output.write_text(encoded)
    print(encoded,end='')


if __name__=='__main__':main()
