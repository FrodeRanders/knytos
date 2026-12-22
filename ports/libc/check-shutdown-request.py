#!/usr/bin/env python3
"""Correlate a copied C lifecycle request, cleanup and exact signed retirement."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def verify(text, case):
    old = case['asid']
    successor = case['successor']
    receipt = successor['previous_retirement']
    assert old == receipt['asid']
    assert receipt['acknowledged'] is True and receipt['forced'] is False
    assert receipt['principal'] == successor['principal'] > 0 and receipt['root_generation'] > 0
    def one(pattern, lines):
        matches = [(i, re.search(pattern, line)) for i, line in lines if re.search(pattern, line)]
        assert len(matches) == 1, (pattern, len(matches))
        return matches[0]

    all_lines = list(enumerate(text.splitlines()))
    retired, _ = one(r'\[supervisor\] deployment retirement completed asid='+str(old)+
        ' generation='+str(receipt['root_generation'])+' principal='+hex(receipt['principal'])+
        r' acknowledged=true forced=false\b', all_lines)
    # ASIDs can be reused after the exact retirement fence. Partition the two
    # root lifetimes by that receipt, never by scalar ASID inequality.
    old_lines = [(i, line) for i, line in all_lines if i < retired and
                 re.search(r'\[EL0 LOG\] lp=\d+ asid='+str(old)+r' ', line)]
    ready, _ = one(r'CABI shutdown request ready$', old_lines)
    query, request = one(r'CABI shutdown request reason=(\d+) deadline_ms=(\d+) repeated=1$', old_lines)
    assert request[1] == '1' and int(request[2]) == case['original_deadline_ms'] > 0
    assert case['request_reason'] == 1 and case['repeated_request_equal'] is True
    drain, _ = one(r'CABI shutdown drain interrupted=1 timeout=1 completed=1 cancelled=1 closed=1$', old_lines)
    fini, _ = one(r'CABI FINI$', old_lines)
    exited, _ = one(r'\[c-runtime\] exit=0 .*remaining_blocks=0\b', old_lines)
    assert not any('[c-runtime] abort' in line for _, line in old_lines)
    ack, _ = one(r'\[supervisor\] deployment shutdown acknowledged asid='+str(old)+
                 ' generation='+str(receipt['root_generation'])+'$', all_lines)
    launched, _ = one(r'\[agent\] launched "c-shutdown-request" generation=2 asid='+
                     str(successor['asid'])+' principal='+hex(successor['principal'])+r'\b', all_lines)
    passed, _ = one(r'\[EL0 LOG\] lp=\d+ asid='+str(successor['asid'])+r' CABI PASS case=0$',
                    [(i, line) for i, line in all_lines if i > retired])
    assert ready < query < drain < fini < exited < ack <= retired < min(launched, passed)
    return dict(asid=old, reason=1, original_deadline_ms=int(request[2]),
        repeated_copy_equal=True, pollset_drained=True, finalizers_before_ack=True, root_generation=receipt['root_generation'],
        principal=receipt['principal'], acknowledged=True, forced=False, successor_asid=successor['asid'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    record = json.loads(args.capture.read_text())
    assert record['outcome'] == 'passed'
    cases = [case for case in record['cases'] if case['case'] == 600]
    assert len(cases) == 1
    raw = (args.capture.parent/'serial.txt').read_bytes()
    text = raw.decode().replace('\r\n', '\n')
    result = verify(text, cases[0])
    old = str(result['asid'])
    corruptions = {
        'missing-request': text.replace('CABI shutdown request reason=', 'missing request reason=', 1),
        'changed-deadline': text.replace('deadline_ms='+str(result['original_deadline_ms'])+' repeated=1',
                                        'deadline_ms=0 repeated=1', 1),
        'wrong-reason': text.replace('CABI shutdown request reason=1', 'CABI shutdown request reason=2', 1),
        'missing-repeat': text.replace(' repeated=1', ' repeated=0', 1),
        'missing-drain': text.replace('CABI shutdown drain ', 'missing drain ', 1),
        'unclosed-pollset': text.replace('cancelled=1 closed=1', 'cancelled=1 closed=0', 1),
        'missing-finalizer': re.sub(r'(asid='+old+r' )CABI FINI', r'\1missing FINI', text, count=1),
        'missing-ack': text.replace('deployment shutdown acknowledged asid='+old,
                                    'missing acknowledgement asid='+old, 1),
        'forced-retirement': text.replace('acknowledged=true forced=false', 'acknowledged=false forced=true', 1),
        'wrong-successor': text.replace('launched "c-shutdown-request" generation=2',
                                        'launched "wrong-request" generation=2', 1),
    }
    for name, corrupted in corruptions.items():
        try:
            verify(corrupted, cases[0])
        except AssertionError:
            pass
        else:
            raise AssertionError('unsafe verifier accepted '+name)
    result.update(serial_sha256=hashlib.sha256(raw).hexdigest(), unsafe_controls_rejected=list(corruptions))
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
