#!/usr/bin/env python3
"""Compare committed audit evidence and path-keyed SHA-256 observations.

Run at the repository root with full history. Read Git blobs, never execute
archive code or resolve evidence paths on the host filesystem.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = 'docs/reports/audits/'
RENAME = 'c164749778b6ad7e07b57a033f52d264518b61ae'
SUBJECT = '304569d9603d3101c4ee224ec10949726d6c1913'


def git(*args):
    return subprocess.check_output(['git', *args]).decode()


def tree(commit):
    entries = {}
    for row in git('ls-tree', '-r', '-z', commit).split('\0'):
        if row:
            meta, name = row.split('\t', 1)
            _, kind, oid = meta.split()
            if kind == 'blob':
                entries[name] = oid
    return entries


def sources(node, roots):
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, str) and re.fullmatch('[a-fA-F0-9]{64}', value):
                if key.partition('/')[0] in roots:
                    yield key, value.lower()
            else:
                yield from sources(value, roots)
    elif isinstance(node, list):
        for item in node:
            yield from sources(item, roots)


def inventory(revision, recover=None, check_inputs=()):
    subject = git('rev-parse', '--verify', '--end-of-options', revision+'^{commit}').strip()
    if git('rev-parse', '--is-shallow-repository').strip() != 'false':
        raise ValueError('full Git history required')
    subprocess.run(['git', 'merge-base', '--is-ancestor', RENAME, subject], check=True)
    before = git('rev-parse', RENAME+'^1').strip()
    old, merge, now = map(tree, (before, RENAME, subject))
    roots = {name.partition('/')[0] for name in old.keys() | now.keys()}
    first = {}
    for line in git('log', '--first-parent', '--no-renames', '--diff-filter=A',
                    '--format=@%H', '--name-only', subject, '--', ROOT).splitlines():
        if line.startswith('@'):
            commit = line[1:]
        elif line:
            first[line] = commit

    if recover:
        recover.mkdir(exist_ok=False)
    recovered = set()
    # Batch by blob ID. The first commit adding a path is a comparison point,
    # not a claim that the experiment ran on that commit or a clean checkout.
    cache = {}
    with subprocess.Popen(['git', 'cat-file', '--batch'], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as reader:
        def blob(oid):
            reader.stdin.write((oid + '\n').encode())
            reader.stdin.flush()
            obj, kind, size = reader.stdout.readline().split()
            if obj.decode() != oid or kind != b'blob':
                raise ValueError(oid)
            data = reader.stdout.read(int(size))
            if reader.stdout.read(1) != b'\n':
                raise ValueError('truncated Git object')
            return data

        def digest(oid):
            if oid and oid not in cache:
                cache[oid] = hashlib.sha256(blob(oid)).hexdigest()
            return cache.get(oid)

        def compare(oid, expected):
            return 'absent' if not oid else 'match' if digest(oid) == expected else 'different'

        for recorded in check_inputs:
            for path, expected in recorded.items():
                if digest(now.get(path)) != expected:
                    raise ValueError(f'input differs from {subject}: {path}')

        files, totals = {}, Counter({'subject.all_match': 0})
        for path in sorted(old.keys() | now.keys()):
            if not path.startswith(ROOT):
                continue
            group = 'reports' if path.endswith('.md') else 'evidence'
            a, b, c = old.get(path), merge.get(path), now.get(path)
            state = ('added' if not a else 'removed' if not c else
                     'unchanged' if a == c else 'changed')
            totals[group + '.' + state] += 1
            if a != b:
                totals[group + '.changed_at_merge'] += 1
            info = dict(before=a, merge=b, subject=c, first=first[path], state=state)
            files[path] = info
            if not c or group == 'reports':
                continue
            info['sha256'] = digest(c)
            if not path.endswith('.json'):
                continue
            current = set(sources(json.loads(blob(c)), roots))
            initial = tree(first[path])
            original = set(sources(json.loads(blob(initial[path])), roots))
            info['initial_claims_removed'] = len(original - current)
            info['subject_claims_added'] = len(current - original)
            for label, claims, snapshot in [('initial', original, initial), ('subject', current, now)]:
                counts = Counter(compare(snapshot.get(key), expected) for key, expected in claims)
                info[label + '_pairs'] = counts
                totals.update({label + '.' + k: v for k, v in counts.items()})
                if claims:
                    totals[label + '.with_pairs'] += 1
                    if counts['match'] == len(claims):
                        totals[label + '.all_match'] += 1
                for key, expected in claims:
                    area = ('archive' if key.startswith(ROOT) else 'other_docs'
                            if key.startswith('docs/') else 'repository')
                    totals[label + '.' + area + '.' + compare(snapshot.get(key), expected)] += 1
            # Only recover a cross-reference when its exact recorded bytes
            # exist in the initial tree. No filename comes from archive input.
            for key, expected in sorted(current):
                if not key.startswith(ROOT) or digest(now.get(key)) == expected:
                    continue
                oid = initial.get(key)
                if digest(oid) != expected:
                    totals['unresolved_cross_references'] += 1
                    continue
                info.setdefault('recoverable', []).append(dict(path=key, sha256=expected, blob=oid))
                if recover and expected not in recovered:
                    with (recover / expected).open('xb') as f:
                        f.write(blob(oid))
                recovered.add(expected)
            if original != current:
                totals['pair_sets_changed'] += 1
            totals['json'] += 1
        reader.stdin.close()
        if reader.wait() != 0:
            raise RuntimeError('git cat-file failed')
    totals['recoverable_blobs'] = len(recovered)
    return dict(subject=subject, before=before, rename=RENAME, totals=totals, files=files)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', default=SUBJECT)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--recover', type=Path, help='new directory for historical cross-reference bytes, named by SHA-256')
    args = parser.parse_args()
    result = inventory(args.revision, args.recover)
    print(json.dumps(result['totals'], indent=2, sort_keys=True))
    if args.output:
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
