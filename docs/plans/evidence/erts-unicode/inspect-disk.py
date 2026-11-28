"""Read-only post-campaign payload and exact-bitmap qualification."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("disk", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    assert args.disk.resolve() != args.output.resolve()
    before = digest(args.disk)
    spec = importlib.util.spec_from_file_location("erts_unicode_fs_inspect", ROOT / "scripts/fs-inspect.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    store = module.ObjectStore(args.disk)
    assert store.is_formatted and not store.errors, store.errors
    used = set(range(store.layout.data_lba))
    objects = []
    for identity, record in sorted(store.objects.items()):
        payload = store.read_object(identity, verify=True)
        ranges = [(record.entry.header_lba, record.entry.header_blocks), *record.extents]
        for lba, count in ranges:
            claimed = set(range(lba, lba+count))
            assert not used.intersection(claimed)
            used.update(claimed)
        objects.append(dict(id=hex(identity), bytes=len(payload), header_lba=record.entry.header_lba,
                            extents=record.extents, payload_sha256=hashlib.sha256(payload).hexdigest()))
    bitmap = store._block_slice(store.layout.bitmap_lba, store.layout.bitmap_blocks)
    allocated = {n for n in range(store.total_blocks) if bitmap[n//8] & (1 << (n % 8))}
    assert used == allocated, dict(unreachable=sorted(allocated-used), unallocated=sorted(used-allocated))
    assert digest(args.disk) == before
    result = dict(disk_sha256=before, disk_bytes=args.disk.stat().st_size, object_count=len(objects),
                  free_blocks=store.total_blocks-len(used), payload_hashes_verified=True,
                  disjoint_allocations=True, bitmap_matches_reachable_allocations=True, objects=objects,
                  inspector_sha256=digest(ROOT / "scripts/fs-inspect.py"))
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Verified {len(objects)} payloads and exact bitmap; {result['free_blocks']} free blocks")


if __name__ == "__main__":
    main()
