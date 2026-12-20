#!/usr/bin/env python3
"""Verify archived bytes and reproduce the explicit-clock phase/cohort results."""
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name, source):
    spec = importlib.util.spec_from_file_location(name, HERE / 'sources' / source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read(name):
    path = HERE / name
    return gzip.decompress(path.read_bytes()) if path.suffix == '.gz' else path.read_bytes()


def main():
    for line in (HERE / 'SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ', 1)
        assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == expected, name
    kernel = load('kernel_probe', 'ports/erts/tests/check-wait-trace.py')
    expiry = load('expiry_probe', 'ports/erts/tests/check-qemu-expiry.py')
    raw = read('runs/diagnostic-run/wait-trace.bin.gz')
    host = read('runs/diagnostic-run/qemu-timer.log.gz')
    captured = json.loads(read('runs/diagnostic-run/result.json.gz'))
    saved_kernel = json.loads(read('diagnostic-kernel-checker.json.gz'))
    assert hashlib.sha256(raw).hexdigest() == captured['wait_trace']['sha256'] == saved_kernel['trace_sha256']
    assert hashlib.sha256(host).hexdigest() == captured['qemu_timer_trace']['log_sha256']
    # The original CLI verified executable idle-loop bytes. Here the archived
    # analysis supplies that PC; replay does not repeat executable qualification.
    pc = int(saved_kernel['idle_wait']['post_wfi_pc'], 16)
    actual_kernel = json.loads(json.dumps(kernel.analyze(raw, captured['wait_trace']['asid'], True, pc)))
    assert all(saved_kernel[key] == value for key, value in actual_kernel.items())
    _, unavailable, rows = kernel.records(raw)
    assert not unavailable
    actual = expiry.analyze(host.decode(), saved_kernel, rows)
    saved = json.loads(read('expiry-checker.json.gz'))
    assert all(saved[key] == value for key, value in actual.items())
    assert saved['campaign_outcome'] == captured['outcome'] == 'failed'
    clock = load('clock_probe', 'ports/erts/tests/check-clock-refresh-service.py')
    default = json.loads(read('runs/default-run/result.json.gz'))
    expected_clock = json.loads(read('default-clock-checker.json'))
    actual_clock = clock.verify(read('runs/default-run/serial.txt').decode(),
                                default['erts_boot_probe']['service']['asid'], 2)
    assert all(expected_clock[key] == value for key, value in actual_clock.items())
    assert default['outcome'] == 'passed'
    print('Archived hashes, kernel stages, expiry phases/cohort and normal clock observations reproduce')


if __name__ == '__main__':
    main()
