#!/usr/bin/env python3
"""Correlate periodic clock publication, prolonged workload and local cleanup."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
LOG=re.compile(r'\[\+\s+([0-9.]+)\] \[EL0 LOG\] lp=(\d+) asid=(\d+) (.*)')
PID=r'(<\d+\.\d+\.\d+>)'
# Deterministic native module from docs/plans/evidence/erts-clock-refresh/sources.
ORIGINAL_BEAM = '53effc8cbd94b0f46f3115bc07b078c6254e30da7cec2e9c39876651f382351d'

def verify(text,asid,schedulers,timer_per_read=False):
    publications,workers,native,markers=[],{},{},Counter();idle=[];ready=[];completed=[];dictionary=[]
    expected=('[log level=INFO id=erts.stdout] clock_refresh_service ready '
              f'workers=4 reads=12000 idle_ms=6500 schedulers={schedulers}')
    for index,line in enumerate(text.splitlines()):
        match=LOG.fullmatch(line)
        if not match or int(match[3])!=asid:continue
        timestamp,lp,body=float(match[1]),int(match[2]),match[4]
        clock=re.fullmatch(r'\[log level=INFO id=erts.time\] BEAM clock refresh '
                          r'sequence=(\d+) attempts=(\d+) age_limit_ms=(\d+)',body)
        if clock:
            sequence,attempts,age=map(int,clock.groups())
            assert lp==0 and 1<=attempts<=4 and age==5000,(lp,body)
            publications.append((sequence,timestamp,index))
        worker=re.fullmatch(r'\{clock_refresh_cleanup,(\d+),'+PID+r'\}',body)
        if worker:
            n,pid=int(worker[1]),worker[2];assert n not in workers
            workers[n]=(pid,index)
        released=re.fullmatch(r'\[log level=INFO id=erts.process\] BEAM process resources released pid='+PID,body)
        if released:native.setdefault(released[1],[]).append(index)
        marker=re.fullmatch(r'\[log level=INFO id=erts.smp\] normal_scheduler=(\d+)',body)
        if marker:markers[int(marker[1]),lp]+=1
        completion=re.fullmatch(r'\{knytos_beam_init_complete,'+PID+','+PID+r'\}',body)
        if completion:completed.append((completion[1],completion[2],index))
        if body=='{clock_refresh_phase,dictionary_checked,300}':dictionary.append(index)
        if body=='{clock_refresh_phase,idle_complete}':idle.append((timestamp,index))
        if body==expected:ready.append((timestamp,index))
    assert len(idle)==len(ready)==1,(idle,ready)
    if timer_per_read:
        assert not dictionary, dictionary
    else:
        assert len(dictionary)==1 and dictionary[0]<idle[0][1],dictionary
    assert len(completed)==1,completed
    assert len(native.get(completed[0][1],[]))==1,completed
    assert ready[0][1]<native[completed[0][1]][0]<completed[0][2],completed
    assert len(publications)>=9,publications
    assert [n for n,_,_ in publications]==list(range(1,len(publications)+1)),publications
    assert sum(i<idle[0][1] for _,_,i in publications)>=3
    assert sum(idle[0][1]<i<ready[0][1] for _,_,i in publications)>=3
    gaps=[b[1]-a[1] for a,b in zip(publications,publications[1:])]
    assert all(0<=gap<5 for gap in gaps),gaps
    assert ready[0][0]-publications[0][1]>=12.5,(publications,ready)
    assert set(workers)==set(range(1,5)) and len({p for p,_ in workers.values()})==4,workers
    for n,(pid,index) in workers.items():
        assert len(native.get(pid,[]))==1,(n,pid)
        assert idle[0][1]<native[pid][0]<index<ready[0][1],(n,pid)
    assert markers==(Counter({(1,1):1,(2,0):1}) if schedulers==2 else Counter()),markers
    return dict(asid=asid,normal_schedulers=schedulers,workers=4,clock_reads=12000,
                publications=len(publications),init_pid=completed[0][0],init_boot_worker=completed[0][1],
                max_observed_gap_seconds=max(gaps),
                observed_duration_seconds=ready[0][0]-publications[0][1],sample_age_limit_ms=5000,
                process_local_cleanup={str(n):p for n,(p,_) in workers.items()})

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('run',type=Path)
    parser.add_argument('--build-manifest',type=Path,required=True);parser.add_argument('--output',type=Path)
    parser.add_argument('--timer-per-read',action='store_true',
                        help='require the original two-millisecond timer fixture and boot budget')
    args=parser.parse_args();record=json.loads(args.run.read_text());build=json.loads(args.build_manifest.read_text())
    if record['outcome']!='passed':
        parser.error('clock qualification requires a passing campaign')
    execution=record['erts_boot_probe'];service=execution['service']
    assert hashlib.sha256(args.build_manifest.read_bytes()).hexdigest()==execution['build_manifest_sha256']
    assert build['unsigned_elf_sha256']==execution['unsigned_elf_sha256']
    assert build['init_completion_notification'] is True
    assert build['clock_reactor']==dict(max_age_ms=5000,interval_ms=1250,publication_attempts=4)
    if args.timer_per_read:
        package=build['packaged_application']
        assert package['boot_timeout_ms']==30000 and package['application']=='clock_refresh_service'
        application,=package['applications']
        assert application['files']['clock_refresh_service.beam']['sha256']==ORIGINAL_BEAM
        assert build['clock_diagnostics'] is False and not build.get('wait_diagnostics')
    assert service['application']=='clock_refresh_service' and service['init']['is_first_process']
    assert service['retirement']['forced'] and not service['retirement']['acknowledged']
    text=(args.run.parent/'serial.txt').read_text();asid=service['asid'];schedulers=build['normal_schedulers']
    assert schedulers in (1,2)
    result=verify(text,asid,schedulers,args.timer_per_read);pid=result['process_local_cleanup']['1']
    assert result['init_pid']==service['init']['pid'] and result['init_boot_worker']==service['init_boot_worker']
    lines=text.splitlines(keepends=True)
    controls={
        'missing-init-completion':text.replace('{knytos_beam_init_complete,','{missing_init_completion,',1),
        'wrong-boot-worker':text.replace('{knytos_beam_init_complete,'+result['init_pid']+','+result['init_boot_worker']+'}',
                                       '{knytos_beam_init_complete,'+result['init_pid']+',<0.999.0>}',1),
        'missing-boot-worker-cleanup':''.join(l for l in lines if f'asid={asid} ' not in l or
            'BEAM process resources released pid='+result['init_boot_worker'] not in l),
        'missing-refresh':text.replace('BEAM clock refresh sequence=2 ','missing_refresh sequence=2 ',1),
        'duplicate-refresh':text.replace('BEAM clock refresh sequence=2 ','BEAM clock refresh sequence=1 ',1),
        'changed-age-policy':text.replace('age_limit_ms=5000','age_limit_ms=50000',1),
        'missing-native-cleanup':''.join(l for l in lines if f'asid={asid} ' not in l or
            f'BEAM process resources released pid={pid}' not in l),
        'wrong-worker-pid':text.replace('{clock_refresh_cleanup,1,'+pid+'}',
                                        '{clock_refresh_cleanup,1,<0.999.0>}',1),
        'missing-idle-phase':text.replace('{clock_refresh_phase,idle_complete}','missing_idle',1),
        'missing-readiness':text.replace('clock_refresh_service ready workers=4','missing_ready workers=4',1),
    }
    if args.timer_per_read:
        result['timer_per_read_ms']=2
        idle_line=next(line for line in lines if f'asid={asid} ' in line and '{clock_refresh_phase,idle_complete}' in line)
        controls['unexpected-dictionary']=text.replace(idle_line,idle_line.replace('idle_complete','dictionary_checked,300')+idle_line,1)
    else:
        controls['missing-dictionary']=text.replace('{clock_refresh_phase,dictionary_checked,300}','missing_dictionary',1)
    if schedulers==2:
        controls['both-normal-markers-on-lp1']=re.sub(
            r'lp=0 asid='+str(asid)+r' (\[log level=INFO id=erts.smp\] normal_scheduler=2)',
            'lp=1 asid='+str(asid)+r' \1',text,count=1)
    for name,corrupted in controls.items():
        try:verify(corrupted,asid,schedulers,args.timer_per_read)
        except AssertionError:continue
        raise AssertionError('unsafe checker control accepted: '+name)
    result['unsafe_checker_controls_rejected']=list(controls)
    encoded=json.dumps(result,indent=2)+'\n'
    if args.output:args.output.write_text(encoded)
    print(encoded,end='')
if __name__=='__main__':main()
