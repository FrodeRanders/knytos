#!/usr/bin/env python3
"""Replay the preserved timer comparison with the captured verifiers."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MATRIX = {
    'installed': {'original2': 1, 'batched2': 1},
    'baseline': {'original2': 2, 'diagnostic2': 1, 'original1': 1},
    'mach': {'original2': 3, 'diagnostic2': 1, 'original1': 2, 'batched2': 1},
}


def read(name):
    data = (HERE / name).read_bytes()
    return gzip.decompress(data) if name.endswith('.gz') else data


def digest(name):
    return hashlib.sha256(read(name)).hexdigest()


def replay():
    if not __debug__:
        raise SystemExit('Run without Python optimization')
    for line in (HERE / 'SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ', 1)
        assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == expected, name
    host = json.loads(read('builds/host.json'))
    baseline = json.loads(read('builds/baseline.json'))
    mach = json.loads(read('builds/mach.json'))
    for field in ('version', 'libraries', 'configuration_sha256', 'options_sha256', 'timer_sha256'):
        assert baseline[field] == mach[field]
    assert mach['darwin_poll_sha256'] == digest('sources/darwin-poll.h.gz')
    assert mach['configuration_sha256'] == digest('builds/config.status.gz')
    assert mach['options_sha256'] == digest('builds/options.json.gz')
    assert baseline['poll_backend'] == 'g_poll-ms' and mach['poll_backend'] == 'darwin-mach-oneshot'
    runs = {f'{profile}-{workload}-{i}' for profile, group in MATRIX.items()
            for workload, total in group.items() for i in range(1, total + 1)}
    assert runs == {p.name for p in (HERE / 'runs').iterdir()}
    images = {}
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        for name in sorted(runs):
            profile, workload, _ = name.split('-')
            for path in ('result.json', 'serial.txt'):
                (root / path).write_bytes(read(f'runs/{name}/{path}.gz'))
            result = json.loads((root / 'result.json').read_bytes())
            assert result['firmware_sha256'] == host['inputs']['edk2-aarch64-code.fd']
            assert result['resource_policy']['sha256'] == digest('sources/erts_kernel.rs.gz')
            assert result['disk_size_mib'] == 64
            argv = result['qemu_arguments']
            for option, value in (('-smp', '2'), ('-m', '512M'), ('-cpu', 'cortex-a710')):
                assert argv[argv.index(option) + 1] == value
            if profile == 'installed':
                assert 'qemu_build' not in result
                assert result['qemu_sha256'] == host['inputs']['qemu-system-aarch64']
            else:
                manifest = f'builds/{profile}.json'
                build = json.loads(read(manifest))
                assert result['qemu_build'] == dict(build, manifest_sha256=digest(manifest))
                assert result['qemu_sha256'] == build['qemu_sha256']
            image = result['images_sha256']['erts-boot-probe.elf']
            assert images.setdefault(workload, image) == image
            manifest = f'builds/{workload}.json.gz'
            (root / 'build.json').write_bytes(read(manifest))
            build = json.loads(read(manifest))
            assert build['normal_schedulers'] == int(workload[-1])
            assert build['packaged_application']['boot_timeout_ms'] == 30000
            assert digest(manifest) == result['erts_boot_probe']['build_manifest_sha256']
            assert all(c['passed'] for c in result['negative_controls'])
            assert len(result['negative_controls']) == (3 if workload == 'batched2' else 1)
            if name == 'baseline-original1-1':
                assert result['outcome'] == 'failed' and not result['cases']
                assert 'service aborted before replacement trigger' in result['error']
                text = (root / 'serial.txt').read_text()
                lines = [line for line in text.splitlines() if ' asid=18 ' in line]
                clocks = [int(n) for n in re.findall(
                    r'lp=0 asid=18 .*clock refresh sequence=(\d+) attempts=1 age_limit_ms=5000', text)]
                assert clocks == list(range(1, 17))
                stages = ['{clock_refresh_phase,idle_complete}', '{removed_failing_handler,default}',
                          'clock_worker_timeout', '[c-runtime] abort']
                positions = [next(i for i, line in enumerate(lines) if stage in line) for stage in stages]
                assert positions == sorted(positions) and 'Aborting user address space 18' in text
                assert 'clock_refresh_service ready' not in text and 'clock_refresh_cleanup' not in text
            else:
                assert result['outcome'] == 'passed'
                assert len(result['cases']) == (12 if workload == 'batched2' else 1)
                assert all(c['passed'] for c in result['cases'])
                service = result['erts_boot_probe']['service']
                assert service['successor']['generation'] == 2
                assert service['successor']['previous_retirement'] == service['retirement']
                assert service['retirement']['asid'] == service['asid']
                assert 'removed_failing_handler' not in (root / 'serial.txt').read_text()
            diagnostic = workload == 'diagnostic2'
            checker = 'check-timer-latency.py' if diagnostic else 'check-clock-refresh-service.py'
            (root / checker).write_bytes(read(f'sources/{checker}.gz'))
            cmd = [sys.executable, '-I', checker, 'result.json', '--build-manifest', 'build.json']
            if workload.startswith('original'):
                cmd.append('--timer-per-read')
            if result['outcome'] == 'failed':
                rejected = subprocess.run(cmd, cwd=root, capture_output=True, timeout=10)
                assert rejected.returncode == 2 and b'requires a passing campaign' in rejected.stderr
                print(name, 'failed: clock_worker_timeout, default handler removal, abort')
                continue
            analysis = json.loads(subprocess.check_output(cmd, cwd=root, timeout=10))
            assert analysis == json.loads(read(f'runs/{name}/check.json.gz')), name
            if diagnostic:
                print(name, result['outcome'], analysis['elapsed_ms'], 'ms application',
                      [w['mean_wait_us'] for w in analysis['workers'].values()], 'us receive')
            else:
                print(name, result['outcome'], round(analysis['observed_duration_seconds'], 6),
                      's first publication to ready')


if __name__ == '__main__':
    replay()
