#!/usr/bin/env python3
"""Check the frozen review bundle. Run at the repository root with full history."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import tempfile

import archive


HERE = Path(__file__).resolve().parent


def check(condition, name):
    if not condition:
        raise ValueError(name)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(name):
    data = (HERE / name).read_bytes()
    return gzip.decompress(data) if name.endswith('.gz') else data


def guest(name, result):
    raw = read(name + '.serial.gz')
    data = read(name + '.manifest.json')
    m = json.loads(data)
    check(result['exit'] == 0 and result['serial_sha256'] == sha(raw), name)
    check(result['manifest_sha256'] == sha(data) and result['kernel_sha256'] == m['kernel_sha256'], name)
    check(m['revision'] == archive.SUBJECT and not m['dirty_paths'], name)
    arm, minimal = name.startswith('arm'), name.endswith('-boot')
    backend = 'iommu=smmuv3' if arm else 'amd-iommu,dma-remap=on' if name == 'amd' else 'intel-iommu'
    check(m['cpus'] == 4 and m['timeout_seconds'] == 180 and
          m['arch'] == ('aarch64' if arm else 'x86_64') and
          any(backend in arg for arg in m['qemu_arguments']), name)
    check(('security_probe.elf' in m['bundle_sha256']) != minimal, name)
    text = raw.decode(errors='replace')
    check('Kernel panic:' not in text and 'DEVELOPMENT image: public fixture trust' in text, name)
    lines = [line for line in text.splitlines()
             if 'SELFTEST COMPLETE:' in line or 'BOOT COMPLETE:' in line]
    check(lines == result['verdict'] and len(lines) == 1, name)
    check('[boot validation] memory passed:' in text, name)
    if minimal:
        check('KNYTOS_BOOT_MODE=minimal' in text and '[store] bootstrap seed complete:' in text and
              lines[0].endswith('BOOT COMPLETE: validation passed; local storage ready; services submitted'), name)
    else:
        count, bitmap = (19, '2003ffff') if arm else (17, '2003bbff')
        check(lines[0].endswith(f'SELFTEST COMPLETE: passed={count} failed=0 pending=0 '
                                f'passed_bitmap=0x{bitmap} failed_bitmap=0x0 pending_bitmap=0x0'), name)
        for marker in ('KNYTOS_BOOT_MODE=tests', '[root recovery registry]', '[caller backing]',
                       '[security] controller RPC:', '[security] probe passed; retired policy fenced'):
            check(marker in text, (name, marker))
    print(name, lines[0])
    return m['tooling_sha256']


def main():
    for line in (HERE / 'SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ')
        check(sha((HERE / name).read_bytes()) == digest, name)
    review = json.loads(read('review.json'))
    check(review['subject'] == archive.SUBJECT, 'subject')
    check(set(review['guest']) == {'arm', 'intel', 'amd', 'arm-boot', 'x86-boot'}, 'roster')
    inputs = [review['inputs']]
    for name, result in review['guest'].items():
        inputs.append(guest(name, result))
    check(review['host']['host']['exit'] == 1 and b'Could not resolve host' in read('host.log.gz'),
          'host setup failure')
    host = read('host-full.log.gz')
    counts = re.findall(rb'test result: ok\. (\d+) passed; (\d+) failed;', host)
    check(review['host']['host-full']['exit'] == 0 and len(counts) == 100 and
          sum(int(n) for n, _ in counts) == 1487 and all(k == b'0' for _, k in counts), 'host')
    deps = review['dependencies']
    check(deps['exit'] == 1 and len(deps['advisories']) == 2 and
          deps['warnings'] == [{'kind': 'yanked', 'package': 'ecdsa', 'version': '0.17.0'}],
          'expected rejected dependency gate')
    print('Recorded dependency gate failed. Replaying a rejection does not clear it.')
    inventory = json.loads(read('resources.json.gz'))
    check(inventory['base_revision'] == archive.SUBJECT and inventory['missing_source_spans'] == 0 and
          inventory['record_count'] == len(inventory['records']) == 2786 and
          Counter(r['kind'] for r in inventory['records']) == inventory['counts_by_kind'], 'resource inventory')
    check(len(review['capacity']) == 5 and
          all(len(profile['metadata_pools']) == 24 for profile in review['capacity'].values()), 'catalog')
    inputs.extend([inventory['kernel_source_sha256'], inventory['capture_inputs_sha256'],
                   {'scripts/audit-resource-inventory.py': inventory['extractor_sha256']}])
    inputs.extend(profile['source_sha256'] for profile in review['capacity'].values())
    with tempfile.TemporaryDirectory() as work:
        dest = Path(work) / 'historical'
        record = archive.inventory(archive.SUBJECT, dest, inputs)
        print('Checked', len(set().union(*inputs)), 'distinct inputs against', archive.SUBJECT)
        check(record == json.loads(read('archive.json.gz')), 'history')
        expected = {r['sha256'] for entry in record['files'].values()
                    for r in entry.get('recoverable', [])}
        check(expected == {p.name for p in dest.iterdir()} and len(expected) == 46 and
              all(sha((dest / h).read_bytes()) == h for h in expected), 'recovery')
        print('Reproduced archive inventory and verified', len(expected), 'distinct historical blobs.')


if __name__ == '__main__':
    main()
