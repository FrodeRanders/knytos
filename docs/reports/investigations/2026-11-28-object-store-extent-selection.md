# Object-store extent selection

Observed 2026-11-28 on `feature/erlang-runtime`, based on
`3ca178afa930261d1158cc2f167dc5063e5ea523` plus the changes identified in the
[evidence manifest](../../plans/evidence/object-store-extent-selection/summary.json).

The previous payload allocator consumed free runs in increasing LBA order and
stopped after sixteen descriptors. It could return `ERR_NO_SPACE` before looking
at a later large run. This is an allocation bug, not an acceptable capacity
limit. The corrected selector considers the complete available region when
fragmentation requires it, while preserving the v4 sixteen-descriptor format.

## Captured reproductions

The [November 28 raw bitmap](../../plans/evidence/erts-console-startup/failed-combined/bitmap-analysis.json)
contains 10,195 free 512-byte blocks. After the first free block is reserved for
the header, the first sixteen free runs supply nineteen blocks for a twenty-block
payload. The old selector fails. The corrected planner chooses twenty blocks
at LBA 22,593 in one descriptor. Its regression consumes the retained bitmap
bytes directly, without changing the historical capture.

The [November 26 free-run summary](../../plans/evidence/erts-mutex-adapter/failed-combined/summary.json)
retains 11,256 free blocks; its original disk image is unavailable. After header
reservation, the first sixteen free runs supply eighteen blocks for a
nineteen-block payload. Reconstructing that summary in the regression selects
nineteen blocks at LBA 21,531 in one descriptor. This is a reconstruction of the
retained runs, not a recovery of the missing original disk.

Both cases reproduce the old selection rejection and admit a valid new plan.
The original live allocator/RPC state was not captured; this establishes the
bitmap-selection defect without attributing every historical persistence error
to it. The failed native campaigns and their diagnostics remain unchanged.

## Allocation contract

The planner first looks for a contiguous fit. Otherwise it retains the sixteen
largest free runs in fixed storage, preferring lower LBAs on equal sizes. Those
runs have maximal representable capacity: if their sum is insufficient, no
other sixteen-run selection can satisfy the same payload request. It takes the
fewest descriptors needed, truncates the final selection to the exact block
count and sorts descriptors by LBA before returning.

The planner is read-only. The service prepares its fallible descriptor vector
before locking the bitmap, then holds one guard through planning and reservation.
No partial payload reservation exists on planning failure. Vector storage is
declared before the guard, so early-return disposal releases the guard before
freeing that storage. The separate one-block header reservation and existing
copy-on-write operation remain in place. Selection performs no disk I/O and
adds no resource owner or cleanup family; the C18 row records its preparation
boundary. See the [current format/allocation contract](../../reference/object-store-format.md).

The sixteen-descriptor bound still rejects genuinely unrepresentable payloads.
This change does not add compaction, change the on-disk grammar, alter committed
allocation retention or qualify uncertain write/flush recovery.

## Validation

Six allocator tests pass, covering both captured cases, replacement of early
small fragments when no contiguous fit exists, exact sixteen-descriptor capacity,
seventeen-run rejection, metadata/device bounds, bitmap padding and zero-length
requests. A deterministic oracle compares every request up to one block beyond
representable capacity across 256 fragmented maps. It checks capacity admission,
minimal descriptor count, exact block totals, ordering, free-block membership
and unchanged input bitmaps.

The 22 object-store service tests, five protocol format tests and five Python
producer/inspector tests pass. Strict AArch64 object-store Clippy passes, as do
the required signed bundled-service build and its byte-for-byte reproduction
check against the final sources. Workspace formatting passes. Host Cargo tests run from
`/private/tmp` with the repository manifest and the pinned nightly toolchain;
the initial invocation from the root instead inherited freestanding `build-std`
settings and failed with duplicate `core` lang items before tests ran.

The full native qualification command uses the already qualified native-console
ERTS build and the same pinned OTP/Picolibc sources:

```sh
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /path/to/native-console --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output /fresh/erts-storage-fixed-full
```

It uses one fresh 16 MiB store and no `--case` filtering. Production deadlines,
disk size and fixture selection are unchanged. Complete ERTS startup remains
M5 work; executing its qualified startup prefixes does not constitute emulator
boot.

All **34 fixtures and three controls pass** in that single guest, including
`c-erts-cpu-log-failed`, whose admission previously failed, and the final
survivor. See the [guest result](../../plans/evidence/object-store-extent-selection/guest-result.json)
and [complete serial capture](../../plans/evidence/object-store-extent-selection/serial.txt).
The controls reject unsupported TLS, descriptor I/O linkage and an invalid
signature. The same pinned native ERTS archives and fixture harness are reused;
only the bundled Rust storage implementation changes runtime behavior.

The [final disk inspection](../../plans/evidence/object-store-extent-selection/disk-inspection.json)
accepts v4 metadata, verifies all 61 object payload hashes, checks that live
headers/extents do not overlap and confirms the persisted bitmap exactly
matches reachable allocations. It retains 10,192 free blocks. The catalog log
object `0x875880ae12092ea9` reaches generation 39 and 10,127 bytes, using twenty
contiguous payload blocks at LBA 22,597. This read-only inspection qualifies
the resulting disk contents, not restart, interruption or power-loss recovery.

| Artifact | SHA-256 |
| --- | --- |
| Guest kernel | `d60ebf8d385f176f5de142dfc67e25195d641cd03e799bbbe48efaab99c2407d` |
| Guest boot image | `de14c638c93764557128816bb598d9b285995686feb437c404e4629e7a3cfbdb` |
| Initial data disk | `fb43e018c284eb510e10cc9414ad5c310dfb7a22d06f7628a76e9e90745db1bc` |
| Final data disk | `4f762a7e882918393770333b7f916aeb5057daf6f95f2dce3f135b4aa3b93890` |

The manifest retains source identities, validation counts and evidence hashes;
the guest result retains the signed image identities, firmware and QEMU
arguments/version. Full disk and executable images remain unversioned; relevant
metadata, payload identities and diagnostics are inline or versioned above.
