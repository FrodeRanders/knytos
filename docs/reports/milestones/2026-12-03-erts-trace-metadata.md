# Native trace metadata

2026-12-03 (Europe/Stockholm; guest records use UTC), based on `eb2140b6`
plus the source and artifact identities in the
[manifest](../../plans/evidence/erts-trace-metadata/summary.json).

Complete actual trace, BIF-trace and breakpoint modules supply an explicit
partial startup metadata stage. The upstream full constructors remain rejected:
one starts a detached managed dispatcher, the other needs real initialized
interpreter opcodes for a trap export. The new stage does not fabricate either
prerequisite or claim full trace initialization.

The actual legacy-session constructor initializes defaults and empty lists.
Actual system/session/tracer RW locks, cleaner/breakpoint mutexes, counters,
NULL-process profile clearing, logger/sequence metadata, empty tracer hash and
breakpoint index follow. The retained hash has seven real callbacks and sixteen
empty buckets. Real metadata getters, atom-only logger replacement, empty hash
lookups and the actual `{legacy,default}` weak-tuple helper execute through exact
worker join. Session `ALIVE` metadata is distinct from active trace delivery.

Fault cases retain every accepted prefix, original backing and pending timer.
Hash bucket rejection retains its private allocated header and held tracer lock
without reading the uninitialized bucket pointer. Worker abort retains busy TSE,
join owner and metadata borrows. No C finalizer, partial-constructor replay or
generic trace cleanup runs. Normal reads leave earlier startup snapshots stable.

| Cases | Qualification boundary |
| --- | --- |
| 451 | Actual metadata construction, reads, logger exchange, legacy weak tuple and exact worker join |
| 452–454 | Repeated/worker construction and missing code-storage prerequisite |
| 455–461 | System/session/cleaner/tracer locks, hash header/buckets and breakpoint lock rejection |
| 462–465 | Out-of-order lower constructors and unsupported full trace/BIF initialization |
| 466–469 | Unsupported message dispatch/hash clear, worker full initialization and early getter |

The first development export failed compilation because its new observer used
`Export.info.op`, which is not an OTP 29 field. The corrected observer examines
the actual trap trampoline and MFA fields. That export ran no guest; the final
qualification uses a fresh export. This was an observer compile error, not an
observed trace-runtime failure.

All three complete modules and the fixture compile with strict warnings. An
unwrapped retained consumer links with no strong imports; only optional weak
getentropy remains. Five omission controls remove every copy of the trace,
BIF-trace, breakpoint, hash or allocator provider before requiring failure.
Nonnative preprocessing preserves all three pinned complete source modules.

The focused guest passes 30 fixtures and three controls. The
fresh full SMP=2 rolling guest passes all 395 fixtures and three
controls, including the nineteen new cases. Its 394
preceding retirement observations cover exact root generations on reused ASID
18 with principal `0x854daa00ca05d5a7`, without forced retirement or lifecycle
acknowledgement. These are fixture-domain receipts, not full-VM shutdown proof.
The normal trace fixture exits with 1237 released blocks,
0 remaining blocks, 2508696 bytes of requested
heap peak and 1632 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 419
persisted payloads, disjoint allocations and the exact reachable bitmap,
leaving 43240 free 512-byte blocks. All
415 staged executable payloads match their signed image
hashes; 4 objects contain runtime store state. The
campaign retains its preselected 192 MiB disk: the preceding campaign left
65731 free blocks. The 256-slot/CQ policy, signed time grants, 5000 ms clock
sample age, 180-second boot and original 60-second transition-plus-fixture
deadlines remain unchanged. Production defaults and storage formats are
unchanged.

Four serial-observation and seven rolling-deployment host tests pass. The
manifest verifies 255 repository input hashes and records
hashes for 131 evidence files; the frozen export contains
162 input identities. The development compile rejection is retained separately
in [its record](../../plans/evidence/erts-trace-metadata/development-compile-failure.json).

The retained `init_emulator` dependency probe still fails linkage with
29 unresolved symbols, against
79 without the new archive in the same
export. It resolves 52 previous names and adds
2 match-trace dependencies. This inventories complete
providers selected by the interpreter's retained handlers; it does not execute
those handlers, initialize the interpreter or qualify managed tracing. The
[probe](../../plans/evidence/erts-trace-metadata/interpreter-probe-result.json)
retains commands and diagnostics for both expected failures.

INFO `erts.trace.metadata` remains a common-console record. Independent logging
capture/subscriptions and file/network sinks remain open. Managed trace delivery,
dynamic sessions/NIF execution, interpreter initialization, official BEAM
execution and orderly OTP shutdown remain open. See the current
[contract](../../reference/erts-trace-metadata.md).
