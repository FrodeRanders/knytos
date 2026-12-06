#!/usr/bin/env python3
"""Check exact native severity/ID/body routing in the signed logger campaign."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

RECORD = re.compile(r"\[\+\s+[0-9.]+\] \[EL0 LOG\] lp=\d+ asid=(\d+) "
                    r"\[log level=(TRACE|DEBUG|INFO|WARN|ERROR|FATAL) id=([^\]]+)\] (.*)")


def expected_records():
    expected = Counter()
    mapping = [('emergency','FATAL'),('alert','FATAL'),('critical','FATAL'),
               ('error','ERROR'),('warning','WARN'),('notice','INFO'),
               ('info','INFO'),('debug','DEBUG')]
    for producer in range(1,5):
        route = 'demo.audit' if producer % 2 else 'demo.worker'
        for item,(otp,native) in enumerate(mapping,1):
            body = f'{otp}: native_logger producer={producer} item={item}'
            expected[native,'erts.otp',body] += 1
            expected[native,route,body] += 1
    for otp,native,event in [('notice','INFO','changed'),('warning','WARN','preserved')]:
        body = f'{otp}: native_logger {event}'
        expected[native,'erts.otp',body] += 1
        expected[native,'demo.audit.v2',body] += 1
    expected['ERROR','erts.otp','error: native_logger removed'] += 1
    for native,route,body in [
        ('TRACE','m'*48,'native_logger max_id'),
        ('FATAL','z','native_logger min_id'),
        ('DEBUG','demo.unaligned','native_logger unaligned'),
        ('INFO','demo.empty',''),
        ('WARN','demo.controls',r'native_logger controls\u{9}A\u{D}B\\C'),
        ('TRACE','demo.frames','λ'*64),
        ('TRACE','demo.frames','λ'*6),
        ('INFO','erts.stdout','native_logger stdout'),
        ('ERROR','erts.stderr','native_logger stderr'),
        ('INFO','erts.stdout','native_logger ready records=69 producers=4'),
    ]:
        expected[native,route,body] += 1
    return expected


def verify(text, asid):
    observed = Counter()
    for line in text.splitlines():
        match = RECORD.fullmatch(line)
        if not match or int(match[1]) != asid:
            continue
        level,route,body = match[2],match[3],match[4]
        if ('native_logger' in body or route.startswith('demo.')
                or route in ('z','m'*48)):
            assert len(body.encode()) <= 128, ('oversized frame',level,route,body)
            observed[level,route,body] += 1
    expected = expected_records()
    assert observed == expected, {'missing':list((expected-observed).items()),
                                  'unexpected':list((observed-expected).items())}
    return {'native_records':sum(observed.values()),'otp_records':69,
            'producers':4,'otp_levels':8,'asid':asid,'exact_routing_verified':True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path, help='completed run-tests.py result.json')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    record = json.loads(args.run.read_text())
    assert record['outcome'] == 'passed'
    service = record['erts_boot_probe']['service']
    assert service['application'] == 'native_logger_service'
    text = (args.run.parent/'serial.txt').read_text()
    result = verify(text,service['asid'])
    # Unsafe controls must be discriminating against the actual passing capture.
    controls = {
        'wrong-severity':text.replace('[log level=WARN id=demo.audit]',
                                      '[log level=INFO id=demo.audit]',1),
        'wrong-id':text.replace('id=demo.worker]','id=demo.wrong]',1),
        'missing-record':text.replace('native_logger producer=1 item=1','missing event',1),
        'duplicate-record':text+'\n'+next(line for line in text.splitlines()
                                          if 'id=demo.audit]' in line)+'\n',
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
