# Current object-store format

Object-store **v4** has one grammar shared by the service, image producer and
read-only inspector. Internal RPC version 1 and its opcodes remain unchanged.

| Record | Current contract |
| --- | --- |
| Superblock | `COBJSTR4`, version 4, exact 80-byte payload in one device block; generation/next ID nonzero; reserved fields/padding zero; CRC32 |
| Directory | Exact 32-byte locator, current CRC salt `0x34444952`; zero-filled unused slots or checksummed generation-bearing tombstones/live entries |
| Object header | `CCOBJHD4`, version 4, exact 384 bytes in one header block; allocated flag; nonzero ID/generation/owner; known attributes; zero reserved/unused fields; CRC32 |
| Extents | Up to 16 descriptors, nonzero block counts and zero reserved words; exact allocation lengths and device bounds checked against the captured layout |

Payload allocation prefers the first contiguous fit. If no single run fits,
it selects from the sixteen largest free runs across the complete data region,
breaking equal-size ties by increasing LBA. It truncates the last selected run
to the exact request and emits descriptors in increasing LBA order. Thus, after
header reservation, a payload that fits any sixteen free runs cannot be rejected
because earlier small holes exhaust the descriptor budget. Actual lack of space
or a payload requiring more than sixteen runs still rejects.

The planner uses fixed storage and does not mutate the bitmap. The service
prepares fallible descriptor storage before locking, then plans and reserves
under one bitmap guard. Rejected planning changes no bits; no partial allocation
rollback or disk I/O occurs in this phase. This selection policy does not change
the v4 grammar, committed-object retention or I/O failure/recovery semantics.

Host-staged signed artifacts carry kernel principal 1. Runtime creation stores
the authenticated creating principal. Ordinary objects require their owner,
kernel authority, explicit shared-read attributes or operator scope grants.
Reserved artifacts remain publicly readable by authenticated callers and
mutable only by kernel/administration authority. Owner zero and caller zero
cannot gain authority through reserved, shared-read or scoped shortcuts.

Both superblock reads must succeed. Only **two zero-filled slots** authorize
first-boot formatting. A valid current slot can recover a blank/corrupt peer;
retired/unsupported format tags reject even alongside a valid current slot.
Nonblank slots without a valid current copy and incompatible device/layout
metadata fail startup without formatting. Two invalid directory copies fail
mount rather than synthesizing an unused slot. Header rejection fails before
allocation-state reconstruction is persisted. A valid newer tombstone still
prevents resurrection from an older live locator.

The old v3 superblock's actual bytes spelled `COJBSTR3`, despite its comment.
That tag is explicitly unsupported; no old decoder or owner-default path is
retained. Checksummed old headers/directories cannot qualify under a current
root tag. Current header lengths cannot expand through a compatibility suffix.

This pre-production change provides rejection, not automatic migration. Once
stores are deployed, changing the grammar/layout requires a separately reviewed,
version-directed and interruption-tested migration preserving committed state.
Do not reset a store on unsupported, corrupt or unreadable metadata. Developer
runners may explicitly request a fresh fixture image; the inspector's explicit
`format` command replaces its specified development image.

Copy-on-write replacement, dual-bank generations, bounded extents, original
operation ownership and backing-retention policy remain unchanged. CRC32 and
FNV-1a detect corruption; they do not authenticate storage or prove power-loss
atomicity. See [S08a evidence](../reports/audits/2026-10-13-protocol-simplification-object-store.md).

## Explicit test image capacity

`scripts/make-nvme-image.py` keeps the standard 16 MiB boot-disk default.
`--size-mib N` explicitly selects 16--1024 MiB using the same v4 layout and
allocation rules. The C campaign runner forwards its `--disk-size-mib N`
selection and records it in the result. Larger signed fixture bundles can use
an explicit 32 MiB image without changing deployed defaults, descriptor limits
or allocation semantics. Default and explicit 16 MiB images are byte-identical
for the same bundle; 32 MiB round trips through the read-only parser as well.
Rejected sizes fail before image creation. This does not qualify persistent
interruption/recovery or change the earlier extent-selection finding.
