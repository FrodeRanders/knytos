#!/usr/bin/env python3
"""Check preserved failed/passing captures and the exact retirement ordering."""
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def manifest(run):
    return json.loads(gzip.decompress((HERE/'runs'/run/'result.json.gz').read_bytes()))


def main():
    for line in (HERE/'SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ', 1)
        assert hashlib.sha256((HERE/name).read_bytes()).hexdigest() == digest, name
    failed, passed = manifest('native-run'), manifest('native-repeat')
    assert failed['outcome'] == 'failed' and passed['outcome'] == 'passed'
    assert len(passed['cases']) == 12 and len(passed['negative_controls']) == 3
    for name in ('c-shutdown-request.elf', 'c-shutdown-successor.elf'):
        assert failed['images_sha256'][name] == passed['images_sha256'][name]
    digest = passed['images_sha256']['c-shutdown-successor.elf']
    initial_names = json.loads((HERE/'runs/native-run/disk-cache-names.json').read_text())
    final_names = json.loads((HERE/'runs/native-repeat/disk-cache-names.json').read_text())
    assert 'sha256-'+digest+'.elf' not in initial_names
    assert 'sha256-'+digest+'.elf' in final_names
    assert 'S3 GET unavailable: connector is not registered' in (HERE/'runs/native-run/serial.txt').read_text()
    spec = importlib.util.spec_from_file_location('lifecycle_request', HERE/'sources/ports/libc/check-shutdown-request.py')
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    raw = (HERE/'runs/native-repeat/serial.txt').read_bytes()
    expected = json.loads((HERE/'request-checker.json').read_text())
    assert hashlib.sha256(raw).hexdigest() == expected['serial_sha256']
    case = next(c for c in passed['cases'] if c['case'] == 600)
    actual = checker.verify(raw.decode().replace('\r\n', '\n'), case)
    assert all(expected[key] == value for key, value in actual.items())
    build = json.loads(gzip.decompress((HERE/'runs/native-repeat/c-clock.build.json.gz').read_bytes()))
    assert hashlib.sha256((HERE/'compiled-header.h').read_bytes()).hexdigest() == build['inputs_sha256']['ports/libc/include/knytos.h']
    for name in ('lib.rs', 'native.rs', 'shutdown.rs'):
        path = 'crates/knytos-cabi/src/'+name
        assert hashlib.sha256((HERE/'sources'/path).read_bytes()).hexdigest() == build['inputs_sha256'][path]
    print('Failure preserved; corrected cache, identical signed images, ABI inputs and exact retirement ordering reproduce')


if __name__ == '__main__':
    main()
