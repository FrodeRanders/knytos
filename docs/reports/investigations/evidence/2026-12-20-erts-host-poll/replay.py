#!/usr/bin/env python3
"""Verify archive hashes, original results and the final stricter host analysis."""
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, HERE/path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    for line in (HERE/'SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ', 1)
        assert hashlib.sha256((HERE/name).read_bytes()).hexdigest() == expected, name
    record = json.loads(gzip.decompress((HERE/'run/result.json.gz').read_bytes()))
    assert record['outcome'] == 'passed'
    raw = gzip.decompress((HERE/'run/observations.jsonl.gz').read_bytes())
    assert hashlib.sha256(raw).hexdigest() == record['raw_sha256']
    for name, key in [('ports/erts/qemu-probe/host-poll.c', 'source_sha256'),
                      ('ports/erts/tests/run-host-poll.py', 'runner_sha256'),
                      ('check-host-poll-capture.py', 'analyzer_sha256')]:
        assert hashlib.sha256((HERE/'sources'/name).read_bytes()).hexdigest() == record[key]
    original = load('capture_analyzer', 'sources/check-host-poll-capture.py')
    assert original.analyze(raw) == record['analysis']
    assert original.analyze((HERE/'run/controls.jsonl').read_bytes(), True) == record['hosted_controls']
    final = load('final_analyzer', 'sources/ports/erts/tests/check-host-poll.py')
    assert final.analyze(raw) == json.loads((HERE/'analysis-final.json').read_text())
    assert final.analyze(raw)['samples'] == 4800
    print('Archived input identities, original host analysis, UBSan controls and final analysis reproduce')


if __name__ == '__main__':
    main()
