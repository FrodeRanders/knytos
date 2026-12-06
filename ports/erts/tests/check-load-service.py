#!/usr/bin/env python3
"""Correlate native OTP system-process publication and on_load cleanup."""
import argparse
import hashlib
import json
from pathlib import Path
import re

LOG = re.compile(r"\[\+\s+[0-9.]+\] \[EL0 LOG\] lp=(\d+) asid=(\d+) (.*)")
PID = r"(<\d+\.\d+\.\d+>)"
PRIORITIES = {"purger":1,"literals":1,"signals_normal":2,
              "signals_high":1,"signals_max":0,"traces":2}
READY = "[log level=INFO id=erts.stdout] load_service ready success=1 rejected=2 callbacks=3 systems=6"


def verify(text, asid):
    published, live, cleanup, native = {}, {}, {}, {}
    ready = []
    for index,line in enumerate(text.splitlines()):
        match = LOG.fullmatch(line)
        if not match or int(match[2]) != asid:
            continue
        body = match[3]
        system = re.fullmatch(r"\[log level=INFO id=erts.boot\] BEAM system process "
                             r"role=([a-z_]+) pid="+PID+r" priority=(\d+)",body)
        if system:
            role,pid,priority = system.groups()
            assert role in PRIORITIES and role not in published,body
            assert int(priority) == PRIORITIES[role],body
            published[role] = (pid,index)
        observed = re.fullmatch(r"\{on_load_system,([a-z_]+),"+PID+r"\}",body)
        if observed:
            role,pid = observed.groups()
            assert role in PRIORITIES and role not in live,body
            live[role] = (pid,index)
        phase = re.fullmatch(r"\{on_load_cleanup,(success|reject1|reject2),"+PID+","+PID+r"\}",body)
        if phase:
            role,callback,loader = phase.groups()
            assert role not in cleanup,body
            cleanup[role] = (callback,loader,index)
        released = re.fullmatch(r"\[log level=INFO id=erts.process\] "
                                r"BEAM process resources released pid="+PID,body)
        if released:
            native.setdefault(released[1],[]).append(index)
        if body == READY:
            ready.append(index)
    assert len(ready) == 1,ready
    assert set(published) == set(live) == set(PRIORITIES),(published,live)
    assert len({pid for pid,_ in published.values()}) == 6,published
    assert set(cleanup) == {"success","reject1","reject2"},cleanup
    participants = [pid for callback,loader,_ in cleanup.values() for pid in (callback,loader)]
    assert len(set(participants)) == 6,cleanup
    assert not set(participants) & {pid for pid,_ in published.values()}
    for role,(pid,index) in live.items():
        assert published[role][0] == pid and published[role][1] < index < ready[0],role
        assert pid not in native,(role,"system process retired before replacement")
    for role,(callback,loader,index) in cleanup.items():
        for pid in (callback,loader):
            assert len(native.get(pid,[])) == 1,(role,pid,native.get(pid))
            assert native[pid][0] < index < ready[0],(role,pid)
    assert cleanup['success'][2] < cleanup['reject1'][2] < cleanup['reject2'][2]
    return dict(asid=asid,system_processes={role:pid for role,(pid,_) in live.items()},
                process_local_cleanup={role:dict(callback=c,loader=l) for role,(c,l,_) in cleanup.items()},
                successful_on_load=1,rejected_on_load=2,callback_private_tables_gone=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--build-manifest',type=Path,required=True)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    record = json.loads(args.run.read_text())
    manifest = json.loads(args.build_manifest.read_text())
    execution = record['erts_boot_probe']
    assert record['outcome'] == 'passed'
    assert hashlib.sha256(args.build_manifest.read_bytes()).hexdigest() == execution['build_manifest_sha256']
    assert manifest['unsigned_elf_sha256'] == execution['unsigned_elf_sha256']
    assert manifest['native_system_processes'] is True
    service = execution['service']
    assert service['application'] == 'load_service'
    assert service['active_applications'] == ['load_service'] and not service['library_applications']
    assert service['retirement']['forced'] and not service['retirement']['acknowledged']
    text = (args.run.parent/'serial.txt').read_text()
    asid = service['asid']
    result = verify(text,asid)
    assert result['system_processes'] == service['system_processes_published']
    lines = text.splitlines(keepends=True)
    callback = result['process_local_cleanup']['success']['callback']
    corruptions = {
        'missing-native-cleanup': ''.join(l for l in lines if f'asid={asid} ' not in l or
            f'BEAM process resources released pid={callback}' not in l),
        'wrong-system-pid': text.replace('{on_load_system,purger,'+result['system_processes']['purger']+'}',
                                         '{on_load_system,purger,<0.999.0>}',1),
        'wrong-system-priority': text.replace('role=purger pid='+result['system_processes']['purger']+' priority=1',
                                             'role=purger pid='+result['system_processes']['purger']+' priority=2',1),
        'duplicate-cleanup-role': text.replace('{on_load_cleanup,reject2,','{on_load_cleanup,reject1,',1),
        'wrong-callback-correlation': text.replace('{on_load_cleanup,success,'+callback+',',
                                                  '{on_load_cleanup,success,<0.999.0>,',1),
        'missing-readiness': text.replace(READY,'missing-ready',1),
    }
    for name,corrupted in corruptions.items():
        try:
            verify(corrupted,asid)
        except AssertionError:
            continue
        raise AssertionError('unsafe checker control accepted: '+name)
    result['unsafe_checker_controls_rejected'] = list(corruptions)
    result['normal_schedulers'] = manifest['normal_schedulers']
    encoded = json.dumps(result,indent=2)+'\n'
    if args.output:
        args.output.write_text(encoded)
    print(encoded,end='')


if __name__ == '__main__':
    main()
