#!/usr/bin/env python3
"""Validate complete hosted wait observations without discarding failed samples."""
import argparse
from collections import Counter, defaultdict
from functools import reduce
import hashlib
import json
from math import gcd
from pathlib import Path

BACKENDS = ('glib', 'select', 'poll')
CONTROL_NAMES = ('retained-descriptor-readiness-with-infinite-budget',
                 'negative-descriptor-ignored', 'invalid-descriptor-is-not-timeout',
                 'eintr-is-not-timeout', 'eintr-retains-absolute-deadline')


def summary(values):
    values = sorted(values)
    return dict(count=len(values), mean=round(sum(values)/len(values), 3),
                p50=round(values[(len(values)-1)//2], 3),
                p95=round(values[(len(values)-1)*95//100], 3),
                min=round(values[0], 3), max=round(values[-1], 3))


def analyze(raw, controls_only=False):
    assert raw and raw.endswith(b'\n'), 'empty or truncated capture'
    rows = [json.loads(line) for line in raw.splitlines()]
    header = rows[0]
    assert set(header) == {'kind', 'schema', 'glib', 'rounds', 'samples', 'resolution_ns'}
    assert header['kind'] == 'header' and header['schema'] == 'knytos.host-poll.v1'
    assert isinstance(header['glib'], str) and len(header['glib'].split('.')) == 3
    assert all(part.isdigit() for part in header['glib'].split('.'))
    assert set(header['resolution_ns']) == {'monotonic', 'raw', 'thread_cpu'}
    assert all(type(v) is int and v > 0 for v in header['resolution_ns'].values())
    rounds = 0 if controls_only else 600
    assert type(header['rounds']) is int and type(header['samples']) is int
    assert header['rounds'] == rounds and header['samples'] == rounds * 8
    controls, samples, saw_sample = [], [], False
    for row in rows[1:]:
        if row.get('kind') == 'control':
            assert not saw_sample and set(row) == {'kind', 'backend', 'name', 'passed'}
            assert row['passed'] is True
            controls.append((row['backend'], row['name']))
        else:
            assert row.get('kind') == 'sample', 'unknown record kind'
            saw_sample = True
            samples.append(row)
    expected_controls = Counter((b, n) for b in BACKENDS for n in CONTROL_NAMES)
    expected_controls.update([('clock', 'ordered-clock-only-observation'),
                              ('cpu', 'thread-cpu-accounting-advances-under-work')])
    assert Counter(controls) == expected_controls
    assert len(samples) == rounds * 8, 'incomplete timing cohort'
    buckets = defaultdict(lambda: defaultdict(list))
    clocks = defaultdict(list)
    expected_order = []
    for r in range(rounds):
        expected_order += [(r, 'clock', 0), (r, 'cpu', 0)]
        for duration in range(2):
            expected_order += [(r, BACKENDS[(r+slot) % 3], 1+((r+duration) % 2))
                               for slot in range(3)]
    previous = None
    for i, (s, expected) in enumerate(zip(samples, expected_order)):
        assert set(s) == {'kind', 'index', 'backend', 'round', 'ms', 'result', 'error',
                          'revents', 'cb', 'mb', 'rb', 're', 'me', 'ce'}
        assert all(type(v) is int for k, v in s.items() if k not in ('kind', 'backend'))
        assert s['index'] == i and (s['round'], s['backend'], s['ms']) == expected
        assert s['result'] == s['error'] == s['revents'] == 0, 'non-timeout timing return'
        assert 0 <= s['cb'] <= s['ce'] and 0 <= s['mb'] <= s['me'] and 0 <= s['rb'] <= s['re']
        if previous is not None:
            assert s['cb'] >= previous['ce'] and s['mb'] >= previous['me'] and s['rb'] >= previous['re']
        previous = s
        cpu, wall, mono = s['ce']-s['cb'], s['re']-s['rb'], s['me']-s['mb']
        if s['backend'] == 'cpu':
            assert cpu > 0 and wall > 0
        values = dict(raw_span=wall, monotonic_span=mono, outer_thread_cpu=cpu,
                      raw_overrun=wall-s['ms']*1000000,
                      signed_off_cpu_lower_estimate=wall-cpu,
                      signed_off_cpu_excess_estimate=wall-cpu-s['ms']*1000000,
                      monotonic_minus_raw_span=mono-wall)
        assert values['signed_off_cpu_lower_estimate'] + cpu == wall
        assert values['signed_off_cpu_excess_estimate'] + cpu == values['raw_overrun']
        group = s['backend'] + ('-'+str(s['ms'])+'ms' if s['ms'] else '')
        for name, value in values.items():
            buckets[group][name].append(value/1000)
        for name, fields in (('monotonic', ('mb', 'me')), ('raw', ('rb', 're')),
                             ('thread_cpu', ('cb', 'ce'))):
            clocks[name].extend(s[k] for k in fields)
    lattice = {}
    for name, values in clocks.items():
        distinct = sorted(set(values))
        deltas = [b-a for a, b in zip(distinct, distinct[1:])]
        lattice[name] = dict(sample_lattice_ns=reduce(gcd, deltas),
                             minimum_positive_delta_ns=min(deltas))
    return dict(schema='knytos.host-poll-analysis.v1', samples=len(samples),
                controls_passed=len(controls), glib=header['glib'],
                advertised_resolution_ns=header['resolution_ns'], observed_clock_lattice=lattice,
                groups_us={g: {n: summary(v) for n, v in series.items()}
                           for g, series in buckets.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    record = json.loads(args.capture.read_text())
    assert record['schema'] == 'knytos.host-poll-capture.v1' and record['outcome'] == 'passed'
    raw = (args.capture.parent / record['raw_file']).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == record['raw_sha256']
    result = analyze(raw)
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
