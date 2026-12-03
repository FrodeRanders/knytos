# Nonyielding iolist helpers and zero-capacity correction

2026-12-03 (Europe/Stockholm; guest records use UTC), based on `83d08f53`
and the source/artifact identities in the
[manifest](../../plans/evidence/erts-iolist/summary.json).

The complete actual iolist module supplies its public nonyielding sizing and
byte-buffer conversion helpers. No Process or opcode state is fabricated; those
upstream helper paths explicitly disable yielding and use no Process argument.
The actual input factory retains two normal binary references throughout sizing,
conversion and exact worker join.

The original complete provider reports success for `[17]` and a zero-capacity
buffer although actual sizing reports one byte. Its control checks unchanged
guard storage without reading any nonexistent output. The shared correction
traverses even zero-capacity input: nonempty data returns OVERFLOW, invalid types
return TYPE_ERROR and valid empty data still succeeds, including deeply nested
empty binaries/lists with NULL output. Numeric capacities beyond the bit-offset
word bound reject before multiplication or traversal. No huge backing allocation
is claimed.

The size helper's nonyielding accumulated-size overflow path now destroys its
dynamic EStack before return. That correction is source-derived; a word-sized
payload is not traversed by this AArch64 campaign. Practical dynamic-stack
success, type-error and copy-overflow cleanup execute. Yielding continuation
ownership is unchanged and remains unqualified. The shared source/header change
is intentional; no whole nonnative-runtime claim is made.

Independent byte/bit oracles check nested byte lists, binaries, bit-offset and
aligned views and improper binary tails. Exact sizes, remaining capacity and
guard bytes match. Type/overflow returns may preserve a copied output prefix;
that scratch remains owned and is not published as successful data. Input terms,
payloads, factory position and both real atomic binary refcounts remain stable.

Allocation/growth faults retain actual traversal backing and the complete source,
buffer, worker/TSE/join/timer owner through terminal abort without finalizers or
replay. Normal exact join precedes explicit release of the two known normal
headers; generic factory/off-heap or managed cleanup remains unqualified.

| Cases | Qualification boundary |
| --- | --- |
| 488 | Exact byte/size/error oracles, zero-capacity validation, deep stack disposal, worker borrows and normal-reference release |
| 489–492 | First stack allocation and stack growth rejection for sizing and conversion |
| 493–494 | Worker conversion growth failure and accepted-input/output retention |
| 495 | Complete original-provider zero-capacity counterexample |

Corrected and original complete providers and the fixture compile with strict
warnings. An
unwrapped retained consumer links with no strong imports; only optional weak
getentropy remains. Five omission controls remove every copy of the iolist,
stack utility, bit-copy, atom or allocator provider before requiring failure.
Exact reapplication of the declared patch reconstructs the complete source,
public header and Make template; the
[reconstruction](../../plans/evidence/erts-iolist/source-rebuild-result.json)
records before/after hashes. Shared source changes intentionally affect
nonnative behavior too; no preservation or whole nonnative-build claim is made.

The focused guest passes 19 fixtures and three controls. The
fresh full SMP=2 rolling guest passes all 421 fixtures and three
controls, including the eight new cases. Its 420
preceding retirement observations cover exact root generations on reused ASID
18 with principal `0x854daa00ca05d5a7`, without forced retirement or lifecycle
acknowledgement. These are fixture-domain receipts, not full-VM shutdown proof.
The normal iolist fixture exits with 1237 released blocks,
0 remaining blocks, 2508696 bytes of requested
heap peak and 1984 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 445
persisted payloads, disjoint allocations and the exact reachable bitmap,
leaving 60616 free 512-byte blocks. All
441 staged executable payloads match their signed image
hashes; 4 objects contain runtime store state. The
campaign retains its preselected 224 MiB disk; the preceding campaign left
72506 free blocks. The 256-slot/CQ policy, signed time grants, 5000 ms clock
sample age, 180-second boot and original 60-second transition-plus-fixture
deadlines remain unchanged. Production defaults and storage formats are
unchanged.

Four serial-observation and seven rolling-deployment host tests pass. The
manifest verifies 264 repository input hashes and records
hashes for 94 evidence files; the frozen export contains
171 input identities.

The retained `init_emulator` dependency probe still fails linkage with
17 unresolved symbols, against
19 without the new archive in the same
export. It resolves 2 previous names and adds
0 names through the retained full-provider closure.
The resolved names are `erts_iolist_size` and `erts_iolist_to_buf`.
These are dependency inventories, not execution or readiness measurements.
Complete provider linkage does not qualify yielding iolist BIFs, iovecs or
message delivery. The
[probe](../../plans/evidence/erts-iolist/interpreter-probe-result.json)
retains commands and diagnostics for both expected failures.

INFO `erts.iolist` and `erts.iolist.control` remain common-console records.
Independent logging capture/sinks, yielding iolist BIFs/iovecs, managed execution,
message delivery, interpreter/BEAM execution and orderly OTP shutdown remain open.
See the current [contract](../../reference/erts-iolist.md).
