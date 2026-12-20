#!/usr/bin/env python3
"""Reproduce both complete host profiles and verify captured input identities."""
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE/'sources/ports/erts/tests'/filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    for line in (HERE/'SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ', 1)
        assert hashlib.sha256((HERE/name).read_bytes()).hexdigest() == digest, name
    for run, source, checker, analysis in (
        ('run-1', 'host-timer-policy.c', 'check-host-timer-policy.py', 'analysis.json'),
        ('default-profile-run', 'host-poll.c', 'check-host-poll.py', 'default-analysis.json')):
        directory = HERE/'runs'/run
        record = json.loads(gzip.decompress((directory/'result.json.gz').read_bytes()))
        assert record['outcome'] == 'passed'
        for path, key in [('ports/erts/qemu-probe/'+source, 'source_sha256'),
                          ('ports/erts/tests/run-host-poll.py', 'runner_sha256'),
                          ('ports/erts/tests/'+checker, 'analyzer_sha256')]:
            assert hashlib.sha256((HERE/'sources'/path).read_bytes()).hexdigest() == record[key]
        raw = gzip.decompress((directory/'observations.jsonl.gz').read_bytes())
        assert hashlib.sha256(raw).hexdigest() == record['raw_sha256']
        module = load(run.replace('-', '_'), checker)
        result = module.analyze(raw)
        assert result == record['analysis'] == json.loads((HERE/analysis).read_text())
        assert result['samples'] == 4800
        assert module.analyze((directory/'controls.jsonl').read_bytes(), True) == record['hosted_controls']
    print('Both complete host profiles, UBSan controls and source/raw identities reproduce')


if __name__ == '__main__':
    main()
