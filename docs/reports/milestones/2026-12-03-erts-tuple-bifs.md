# Native tuple/list BIFs and logical process memory

2026-12-03 (Europe/Stockholm; guest records use UTC), based on `9c9e233a`
and the source/artifact identities in the
[manifest](../../plans/evidence/erts-tuple-bifs/summary.json).

Complete actual `bif.c` and `erl_process_dump.c` supply tuple/list operations and
private-queue memory accounting on the actual unpublished pseudo-process.
Its PID remains invalid, scheduler data null and real process index empty.
No runnable Erlang process, interpreter or trap dispatcher is published.

Exact result vectors cover tuple construction, size/elements, replacement,
append/insert/delete, both list conversions, empty/single-element/boundary
cases and invalid types/indices/improper lists. Source tuples stay unchanged.
An independent dictionary-copy oracle checks copied pairs and nested tuple
keys/values, then repeats after worker replacement of the source value.

Actual memory queries cover initial Process size, attached heap capacity,
dictionary allocation and exact ordinary fragment-word increases. These are
ERTS logical diagnostics, not kernel charges or physical receipts. Signal
accounting in transit rejects before observation/fetch. Trap initialization
checks the actual opcode readiness predicate; the uninitialized jump-table
profile rejects before changing canary storage. Complete-provider linkage does
not qualify send/group-leader mutation or successful opcode/trap initialization.

BADARG from a late invalid tuple override retains its accepted fragment and
original chain through subsequent work and actual cleanup. Allocation/unsupported
operation failures instead retain all accepted inputs, dictionary/copy regions,
fragments, locks, trap scratch, timer and backing through terminal abort.
Worker terminal cases retain busy TSE and join owner without C finalizers.
Normal exact join ends borrows before dictionary erasure, heap detachment and
actual pseudo-process plain-fragment/lock cleanup.

| Cases | Qualification boundary |
| --- | --- |
| 480 | Exact BIF/copy oracles, BADARG ownership, memory counts, worker replacement and consuming cleanup |
| 481–483 | First construction, second update and conversion fragment allocation rejection |
| 484–485 | Unsupported signal-in-transit accounting and trap initialization before actual opcodes |
| 486–487 | Worker accepted-owner retention and unchanged trap storage on rejection |

Both complete modules and the fixture compile with strict warnings. An
unwrapped retained consumer links with no strong imports; only optional weak
getentropy remains. Five omission controls remove every copy of the BIF,
process-dump, heap-allocation utility, process or allocator provider before
requiring failure.
Nonnative preprocessing preserves both pinned complete source modules.

The focused guest passes 19 fixtures and three controls. The
fresh full SMP=2 rolling guest passes all 413 fixtures and three
controls, including the eight new cases. Its 412
preceding retirement observations cover exact root generations on reused ASID
18 with principal `0x854daa00ca05d5a7`, without forced retirement or lifecycle
acknowledgement. These are fixture-domain receipts, not full-VM shutdown proof.
The normal tuple-BIF fixture exits with 1237 released blocks,
0 remaining blocks, 2508696 bytes of requested
heap peak and 2032 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 437
persisted payloads, disjoint allocations and the exact reachable bitmap,
leaving 72506 free 512-byte blocks. All
433 staged executable payloads match their signed image
hashes; 4 objects contain runtime store state. The
campaign preselects 224 MiB because the preceding 192 MiB campaign left
19604 free blocks. The 256-slot/CQ policy, signed time grants, 5000 ms clock
sample age, 180-second boot and original 60-second transition-plus-fixture
deadlines remain unchanged. Production defaults and storage formats are
unchanged.

Four serial-observation and seven rolling-deployment host tests pass. The
manifest verifies 261 repository input hashes and records
hashes for 87 evidence files; the frozen export contains
168 input identities.

The normal INFO record reports 17232
logical baseline bytes and 128
fragment bytes, matching actual private-queue queries before cleanup.

The retained `init_emulator` dependency probe still fails linkage with
19 unresolved symbols, against
21 without the new archive in the same
export. It resolves 4 previous names and adds
2 names through the retained full-provider closure.
The resolved names are `erl_send`, `erts_init_trap_export`,
`erts_process_memory` and `erts_set_group_leader`; the added dependencies are
`erts_iolist_size` and `erts_iolist_to_buf`.
These are dependency inventories, not execution or readiness measurements.
Complete BIF-provider linkage does not qualify message delivery, group-leader
mutation or successful trap initialization. The
[probe](../../plans/evidence/erts-tuple-bifs/interpreter-probe-result.json)
retains commands and diagnostics for both expected failures.

INFO `erts.bif.tuples` records logical baseline/fragment bytes in the common
console. Independent logging capture/sinks remain open, along with full
interpreter/BEAM execution, live process scheduling, managed tracing/GC,
literal/NIF retirement and orderly OTP shutdown. See the current
[contract](../../reference/erts-tuple-bifs.md).
