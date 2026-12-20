#!/usr/bin/env python3
"""Validate complete absolute-timer policy comparisons and their exact epochs."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('host_poll_stats', Path(__file__).with_name('check-host-poll.py'))
stats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stats)
BACKENDS = ('default', 'critical', 'glib')
DURATIONS = (500000, 1000000, 1500000, 2000000)
CONTROLS = tuple(b+'-'+n for b in BACKENDS[:2] for n in (
    'expiry-identity', 'readiness-delete-reuse', 'eintr-retains-then-cancels', 'repeated-eintr-one-deadline')) + (
    'error-receipt-is-not-expiry', 'glib-retained-descriptor-readiness')


def analyze(raw, controls_only=False):
    assert raw and raw.endswith(b'\n'), 'empty or partial capture'
    rows = [json.loads(line) for line in raw.splitlines()]
    h = rows[0]
    assert set(h) == {'kind', 'schema', 'samples', 'rounds', 'timebase_numer', 'timebase_denom',
                      'qos', 'relative_priority', 'glib', 'monotonic_resolution_ns', 'cpu_resolution_ns'}
    assert h['kind'] == 'header' and h['schema'] == 'knytos.host-timer-policy.v1'
    assert all(type(v) is int for k, v in h.items() if k not in ('kind', 'schema', 'glib'))
    assert h['timebase_numer'] > 0 and h['timebase_denom'] > 0
    assert h['qos'] >= 0 and h['monotonic_resolution_ns'] > 0 and h['cpu_resolution_ns'] > 0
    assert isinstance(h['glib'], str) and len(h['glib'].split('.')) == 3
    assert all(part.isdigit() for part in h['glib'].split('.'))
    rounds = 0 if controls_only else 400
    assert h['rounds'] == rounds and h['samples'] == rounds*12
    controls, samples = [], []
    for row in rows[1:]:
        if row.get('kind') == 'control':
            assert not samples and set(row) == {'kind', 'name', 'passed'} and row['passed'] is True
            controls.append(row['name'])
        else:
            assert row.get('kind') == 'sample'
            samples.append(row)
    assert Counter(controls) == Counter(CONTROLS)
    assert len(samples) == rounds*12
    numer, denom = h['timebase_numer'], h['timebase_denom']
    expected_order = [(r, BACKENDS[(r+b) % 3], DURATIONS[(r+d) % 4])
                      for r in range(rounds) for d in range(4) for b in range(3)]
    series = defaultdict(lambda: defaultdict(list))
    pairs = defaultdict(dict)
    previous, epoch = None, 8  # controls consume exactly eight timer epochs
    for i, (s, expected) in enumerate(zip(samples, expected_order)):
        assert set(s) == {'kind', 'index', 'round', 'backend', 'request', 'flags', 'begin', 'end',
            'target', 'epoch', 'cb', 'mb', 'me', 'ce', 'count', 'error', 'timer', 'readable',
            'ident', 'filter', 'event_flags', 'event_fflags', 'data', 'udata'}
        assert all(type(v) is int for k, v in s.items() if k not in ('kind', 'backend'))
        assert s['index'] == i and (s['round'], s['backend'], s['request']) == expected
        ticks = (s['request']*denom+numer-1)//numer
        assert 0 <= s['begin'] <= s['target'] <= s['end']
        assert s['target'] == s['begin']+ticks
        assert 0 <= s['cb'] <= s['ce'] and 0 <= s['mb'] <= s['me']
        if previous is not None:
            assert s['begin'] >= previous['end'] and s['cb'] >= previous['ce'] and s['mb'] >= previous['me']
        previous = s
        assert not s['error'] and not s['readable']
        if s['backend'] == 'glib':
            assert all(s[k] == 0 for k in ('flags', 'epoch', 'count', 'timer', 'ident', 'filter',
                                          'event_flags', 'event_fflags', 'data', 'udata'))
            effective = ((s['request']+999999)//1000000)*1000000
        else:
            epoch += 1
            assert s['epoch'] == s['udata'] == epoch
            assert s['flags'] == (0x128 if s['backend'] == 'critical' else 0x108)
            assert s['count'] == s['timer'] == s['ident'] == s['data'] == 1 and s['filter'] == -7
            assert s['event_flags'] >= 0 and not s['event_flags'] & ~0x35
            assert s['event_fflags'] >= 0 and not s['event_fflags'] & ~s['flags']
            effective = Fraction(ticks*numer, denom)
        wall = Fraction((s['end']-s['begin'])*numer, denom)
        cpu = s['ce']-s['cb']
        values = dict(wall_span=wall, outer_cpu=cpu, conversion_rounding=effective-s['request'],
            beyond_effective_budget=wall-effective, target_to_return=wall-s['request'],
            signed_off_cpu_excess=wall-s['request']-cpu, monotonic_span=s['me']-s['mb'])
        assert values['conversion_rounding']+values['beyond_effective_budget'] == values['target_to_return']
        group = s['backend']+'-'+str(s['request'])+'ns'
        for name, value in values.items():
            series[group][name].append(float(value/1000))
        pairs[s['round'], s['request']][s['backend']] = wall
    differences = defaultdict(list)
    for (_, duration), values in pairs.items():
        assert set(values) == set(BACKENDS)
        differences[str(duration)+'ns'].append(float((values['default']-values['critical'])/1000))
    return dict(schema='knytos.host-timer-policy-analysis.v1', samples=len(samples),
        controls_passed=len(controls), glib=h['glib'], requested_qos=h['qos'], relative_priority=h['relative_priority'],
        timebase_ns_per_tick=dict(numer=numer, denom=denom),
        advertised_resolution_ns=dict(monotonic=h['monotonic_resolution_ns'], thread_cpu=h['cpu_resolution_ns']),
        groups_us={g: {n: stats.summary(v) for n, v in metrics.items()} for g, metrics in series.items()},
        paired_default_minus_critical_us={d: stats.summary(v) for d, v in differences.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    record = json.loads(args.capture.read_text())
    assert record['schema'] == 'knytos.host-timer-policy-capture.v1' and record['outcome'] == 'passed'
    raw = (args.capture.parent/record['raw_file']).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == record['raw_sha256']
    result = analyze(raw)
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
