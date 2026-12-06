#!/usr/bin/env python3
"""Verify distinct normal scheduler/LP markers and cross-scheduler results."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

RECORD = re.compile(r"\[\+\s+[0-9.]+\] \[EL0 LOG\] lp=(\d+) asid=(\d+) "
                    r"\[log level=INFO id=erts.smp\] (.*)")


def verify(text, asid):
    markers = Counter()
    lanes = Counter()
    for line in text.splitlines():
        match = RECORD.fullmatch(line)
        if not match or int(match[2]) != asid:
            continue
        lp,body = int(match[1]),match[3]
        marker = re.fullmatch(r'normal_scheduler=([12])',body)
        if marker:
            markers[int(marker[1]),lp] += 1
        else:
            lanes[body] += 1
    assert markers == Counter({(1,1):1,(2,0):1}), dict(markers)
    expected = Counter({f'lane={n} scheduler={n} messages=1000 checksum=500500':1
                        for n in (1,2)})
    assert lanes == expected, dict(lanes)
    return {'normal_schedulers':2,'normal_scheduler_processors':[1,0],
            'messages':2000,'checksum':1001000,'per_lane_gc_completed':True,
            'native_lp_markers_verified':True,'asid':asid}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    record = json.loads(args.run.read_text())
    assert record['outcome'] == 'passed'
    service = record['erts_boot_probe']['service']
    assert service['application'] == 'smp_service'
    text = (args.run.parent/'serial.txt').read_text()
    result = verify(text,service['asid'])
    assert service['retirement']['forced'] and not service['retirement']['acknowledged']
    # A logical scheduler number alone is insufficient physical-LP evidence.
    line = next(line for line in text.splitlines() if 'normal_scheduler=2' in line)
    assert 'lp=0 ' in line
    controls = {
        'both-on-lp1':text.replace(line,line.replace('lp=0 ','lp=1 ')),
        'missing-normal-marker':text.replace(line+'\n',''),
        'duplicate-normal-marker':text+'\n'+line+'\n',
        'wrong-checksum':text.replace('messages=1000 checksum=500500',
                                      'messages=1000 checksum=500501',1),
    }
    for name,bad in controls.items():
        try:
            verify(bad,service['asid'])
        except AssertionError:
            continue
        raise AssertionError('unsafe checker control accepted: '+name)
    result['unsafe_checker_controls_rejected'] = list(controls)
    if args.output:
        args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
