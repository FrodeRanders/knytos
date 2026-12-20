#!/usr/bin/env python3
"""Reject incomplete or reclassified host campaigns; retain signed clock effects."""
import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('host_poll', ROOT/'ports/erts/tests/check-host-poll.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def encode(rows):
    return ('\n'.join(json.dumps(row) for row in rows)+'\n').encode()


def main():
    rows = [dict(kind='header', schema='knytos.host-poll.v1', glib='2.90.2', rounds=600,
                 samples=4800, resolution_ns=dict(monotonic=1000, raw=1, thread_cpu=1000))]
    for backend in probe.BACKENDS:
        for name in probe.CONTROL_NAMES:
            rows.append(dict(kind='control', backend=backend, name=name, passed=True))
    rows += [dict(kind='control', backend='clock', name='ordered-clock-only-observation', passed=True),
             dict(kind='control', backend='cpu', name='thread-cpu-accounting-advances-under-work', passed=True)]
    prefix = len(rows)
    for r in range(600):
        order = [('clock', 0), ('cpu', 0)]
        for duration in range(2):
            order += [(probe.BACKENDS[(r+slot) % 3], 1+((r+duration) % 2)) for slot in range(3)]
        for backend, ms in order:
            i = len(rows)-prefix
            start = 10000000*(i+1)
            wall = ms*1000000+400000 if ms else (1000000 if backend == 'cpu' else 0)
            cpu = 20000 if ms else wall+1000
            rows.append(dict(kind='sample', index=i, backend=backend, round=r, ms=ms,
                result=0, error=0, revents=0, cb=start, mb=start, rb=start,
                re=start+wall, me=start+wall, ce=start+cpu))
    result = probe.analyze(encode(rows))
    assert result['samples'] == 4800 and result['controls_passed'] == 17
    assert result['groups_us']['glib-1ms']['raw_overrun']['mean'] == 400
    assert result['groups_us']['glib-1ms']['signed_off_cpu_lower_estimate']['mean'] == 1380
    assert result['groups_us']['glib-1ms']['signed_off_cpu_excess_estimate']['mean'] == 380
    assert result['groups_us']['clock']['signed_off_cpu_lower_estimate']['mean'] == -1
    assert result['groups_us']['cpu']['signed_off_cpu_lower_estimate']['mean'] == -1
    checks = ['complete-cohort-exact-accounting-and-signed-control-effects']

    def reject(name, changed):
        try:
            probe.analyze(encode(changed))
        except AssertionError:
            checks.append(name)
        else:
            raise AssertionError('accepted '+name)

    reject('missing-sample', rows[:-1])
    reject('duplicate-sample', rows+[rows[-1]])
    reject('missing-control', rows[:1]+rows[2:])
    reject('duplicate-control', rows[:1]+[rows[1]]+rows[1:])
    for name, index, key, value in (
        ('wrong-schema', 0, 'schema', 'unknown'),
        ('changed-round-budget', 0, 'rounds', 601),
        ('boolean-round-budget', 0, 'rounds', True),
        ('failed-control', 1, 'passed', False),
        ('readiness-is-not-timeout', prefix+2, 'result', 1),
        ('error-is-not-timeout', prefix+2, 'result', -1),
        ('nonzero-error', prefix+2, 'error', 4),
        ('unexpected-event', prefix+2, 'revents', 1),
        ('wrong-backend-order', prefix+2, 'backend', 'poll'),
        ('wrong-duration', prefix+2, 'ms', 3),
        ('wrong-round', prefix+2, 'round', 1),
        ('boolean-sample-field', prefix+2, 'result', False),
        ('reversed-inner-clock', prefix+2, 're', 0),
        ('reversed-outer-clock', prefix+2, 'ce', 0),
        ('cross-sample-clock-reversal', prefix+3, 'rb', 1),
        ('cpu-control-must-advance', prefix+1, 'ce', rows[prefix+1]['cb']),
        ('unknown-record', prefix+2, 'kind', 'unknown')):
        changed = copy.deepcopy(rows)
        changed[index][key] = value
        reject(name, changed)
    try:
        probe.analyze(encode(rows)[:-1])
    except AssertionError:
        checks.append('partial-final-record')
    else:
        raise AssertionError('accepted partial record')
    print(json.dumps(dict(controls=checks, passed=len(checks)), indent=2))


if __name__ == '__main__':
    main()
