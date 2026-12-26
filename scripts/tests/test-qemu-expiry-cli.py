#!/usr/bin/env python3
"""Reject mismatched diagnostic inputs before SDK work or service admission."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def main():
    checks = []
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        image = work / 'beam.elf'
        image.write_bytes(b'CLI control, never executable')
        (work / 'result.json').write_text(json.dumps(dict(
            schema='knytos.erts-boot-probe.v1', experimental=True,
            unsigned_elf_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
            workload='service', normal_schedulers=1, normal_scheduler_processors=[1])))
        binary = work / 'qemu'
        binary.write_bytes(b'CLI control emulator, never executable')
        catalog = work / 'events'
        catalog.write_text('CLI control catalog')
        manifest = work / 'qemu.json'
        identity = dict(schema='knytos.qemu-timer-build.v1', experimental=True,
            diagnostic=True, qemu_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
            probe_protocol='knytos.qemu-expiry.v1', poll_backend='g_poll-ms',
            event_catalog_sha256=hashlib.sha256(catalog.read_bytes()).hexdigest())
        base = [sys.executable, str(ROOT / 'ports/libc/run-tests.py'),
            '--picolibc-source', str(work / 'unused-picolibc'), '--output', str(work / 'unused-output'),
            '--erts-boot-probe-elf', str(image), '--erts-boot-probe-only',
            '--erts-wait-trace', '--erts-qemu-expiry-trace',
            '--qemu-binary', str(binary), '--qemu-build-record', str(manifest),
            '--qemu-event-catalog', str(catalog)]
        untraced = ('--erts-wait-trace', '--erts-qemu-expiry-trace')
        no_trace_inputs = (*untraced, '--qemu-event-catalog')
        for name, changes, remove, extra, expected in (
            ('binary-mismatch', {'qemu_sha256': '0'*64}, (), (), 'does not match'),
            ('wrong-schema', {'schema': 'unknown'}, (), (), 'does not match'),
            ('non-diagnostic', {'diagnostic': False}, (), (), 'diagnostic emulator variant'),
            ('wrong-protocol', {'probe_protocol': 'unknown'}, (), (), 'probe protocol'),
            ('wrong-backend', {'poll_backend': 'unknown'}, (), (), 'probe protocol'),
            ('catalog-mismatch', {'event_catalog_sha256': '0'*64}, (), (), 'catalog does not match'),
            ('missing-catalog', {}, ('--qemu-event-catalog',), (), 'requires --qemu-event-catalog'),
            ('missing-wait-trace', {}, ('--erts-wait-trace',), (), 'requires --erts-wait-trace'),
            ('untraced-diagnostic', {}, no_trace_inputs, (), 'non-diagnostic timer build'),
            ('untraced-unknown-policy', {'diagnostic': False, 'poll_backend': 'unknown'},
             no_trace_inputs, (), 'non-diagnostic timer build'),
            ('untraced-catalog', {'diagnostic': False}, untraced, (), 'without an event catalog'),
            ('untraced-missing-identity', {'diagnostic': False},
             (*no_trace_inputs, '--qemu-build-record'), (), 'requires a packaged service and --qemu-build-record'),
            ('mach-expiry-probe', {'diagnostic': False, 'poll_backend': 'darwin-mach-oneshot'},
             (), (), 'diagnostic emulator variant'),
            ('conflicting-profiles', {}, (), ('--erts-qemu-timer-trace',), 'select one host trace profile')):
            manifest.write_text(json.dumps(dict(identity, **changes)))
            command = base.copy()
            for flag in remove:
                index = command.index(flag)
                del command[index:index + (2 if flag in ('--qemu-event-catalog', '--qemu-build-record') else 1)]
            result = subprocess.run(command + list(extra), cwd=work, capture_output=True,
                                    text=True, timeout=15)
            assert result.returncode == 2 and expected in result.stderr, (name, result.stderr)
            checks.append(name)
        assert sorted(p.name for p in work.iterdir()) == ['beam.elf', 'events', 'qemu', 'qemu.json', 'result.json']
    print(json.dumps(dict(controls=checks, passed=len(checks)), indent=2))


if __name__ == '__main__':
    main()
