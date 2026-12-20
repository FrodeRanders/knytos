#!/usr/bin/env python3
"""Reject policy, epoch, deadline and outcome substitution in timer campaigns."""
import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('policy_probe', ROOT/'ports/erts/tests/check-host-timer-policy.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def encode(rows):
    return ('\n'.join(json.dumps(r) for r in rows)+'\n').encode()


def main():
    rows = [dict(kind='header', schema='knytos.host-timer-policy.v1', samples=4800, rounds=400,
        timebase_numer=125, timebase_denom=3, qos=0, relative_priority=0, glib='2.90.2',
        monotonic_resolution_ns=1000, cpu_resolution_ns=42)]
    rows += [dict(kind='control', name=n, passed=True) for n in probe.CONTROLS]
    prefix, epoch = len(rows), 8
    for r in range(400):
        for d in range(4):
            request = probe.DURATIONS[(r+d) % 4]
            for b in range(3):
                backend = probe.BACKENDS[(r+b) % 3]
                i = len(rows)-prefix
                begin, clock = (i+1)*1000000, (i+1)*10000000
                ticks = (request*3+124)//125
                glib = backend == 'glib'
                effective = ((request+999999)//1000000)*1000000 if glib else request
                extra = 10000 if backend == 'critical' else effective//4
                span = effective+extra
                if not glib:
                    epoch += 1
                flags = 0 if glib else (0x128 if backend == 'critical' else 0x108)
                rows.append(dict(kind='sample', index=i, round=r, backend=backend, request=request,
                    flags=flags, begin=begin, target=begin+ticks, end=begin+span*3//125,
                    epoch=0 if glib else epoch, cb=clock, ce=clock+20000, mb=clock, me=clock+span,
                    count=0 if glib else 1, error=0, timer=0 if glib else 1, readable=0,
                    ident=0 if glib else 1, filter=0 if glib else -7, event_flags=0 if glib else 0x30,
                    event_fflags=flags, data=0 if glib else 1, udata=0 if glib else epoch))
    a = probe.analyze(encode(rows))
    assert a['samples'] == 4800 and a['controls_passed'] == 10
    assert a['paired_default_minus_critical_us']['500000ns']['mean'] == 115
    assert a['groups_us']['glib-500000ns']['conversion_rounding']['mean'] == 500
    assert a['groups_us']['critical-500000ns']['signed_off_cpu_excess']['mean'] == -10
    checks = ['complete-cohort-conversion-pairing-and-signed-cpu-accounting']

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
    for name, index, key, value in (
        ('wrong-schema', 0, 'schema', 'unknown'), ('zero-timebase', 0, 'timebase_denom', 0),
        ('changed-rounds', 0, 'rounds', 401), ('boolean-rounds', 0, 'rounds', True),
        ('failed-control', 1, 'passed', False), ('wrong-policy', prefix+1, 'flags', 0x108),
        ('wrong-order', prefix, 'backend', 'critical'), ('changed-duration', prefix, 'request', 500001),
        ('reused-epoch', prefix, 'epoch', 8), ('stale-event', prefix, 'udata', 8),
        ('changed-target', prefix, 'target', rows[prefix]['target']+1),
        ('early-timer', prefix, 'end', rows[prefix]['target']-1),
        ('readiness-is-not-expiry', prefix, 'readable', 1), ('error-is-not-expiry', prefix, 'error', 4),
        ('missing-expiry', prefix, 'timer', 0), ('wrong-filter', prefix, 'filter', -1),
        ('coalesced-extra-event', prefix, 'count', 2), ('wrong-ident', prefix, 'ident', 2),
        ('error-event-flag', prefix, 'event_flags', 0x4000),
        ('unrequested-policy-return', prefix, 'event_fflags', 0x128),
        ('wrong-expiration-count', prefix, 'data', 2), ('glib-cannot-adopt-timer', prefix+2, 'epoch', 9),
        ('boolean-integer', prefix, 'error', False), ('reversed-cpu', prefix, 'ce', 0),
        ('clock-reversal-between-samples', prefix+1, 'begin', 0)):
        bad = copy.deepcopy(rows)
        bad[index][key] = value
        reject(name, bad)
    try:
        probe.analyze(encode(rows)[:-1])
    except AssertionError:
        checks.append('partial-final-record')
    else:
        raise AssertionError('accepted partial record')
    print(json.dumps(dict(controls=checks, passed=len(checks)), indent=2))


if __name__ == '__main__':
    main()
