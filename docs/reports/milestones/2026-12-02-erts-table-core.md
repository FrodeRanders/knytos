# Native empty VM tables and message-reference pool

2026-12-02 (Europe/Stockholm; guest records use UTC), based on `4c4c6cb4`
plus source and artifact identities in the
[manifest](../../plans/evidence/erts-table-core/summary.json).

Signed native fixtures execute the next five actual `erl_init` constructors:
exports, records, modules, registration and the message-reference pool. Native
startup shares the same constructor entry. Readiness remains separate from
managed scheduling, table mutation and interpreter execution.

## Constructors and retained graph

Export and record initialization each construct a staging rwlock and three
empty hash/index tables. Modules construct three empty hash/index tables and
three old-code rwlocks before initializing their byte counter. Registration
constructs its actual rwlock and empty hash. Message initialization constructs
the actual scheduler-preferred reference pool for the selected one-scheduler
layout. No scheduler TSD or managed progress participant is installed.

Actual constructor entry explicitly selects each observed table family; fun
and export tables share an allocator type. Index observers distinguish entered
work, accepted hashes and accepted
directories. They live in the actual index object, so earlier archives need no
later constructor provider to initialize their own indices. Snapshots take no
locks and read only completed prefixes. Lock/hash/directory rejection preserves
the complete original graph; no partial cleanup, finalizer or physical replay
is added. Status wrappers inject at actual allocator/mutex boundaries, not by
simulating physical memory exhaustion.

Native workers use actual empty export and record lookups under their staging
locks, and module lookup with the real old-code locks. An actual message-reference
allocation uses the common fallback with scheduler TSD null. The experiment
retains that unpublished reference through exact join, then consumes it through
`erts_free_message_ref`. The original scheduler pool remains idle. Earlier atom,
code, post-scheduler, layout and progress snapshots remain unchanged.

| Cases | Qualification boundary |
| --- | --- |
| 360 | Complete constructors, empty lookups, worker fallback ownership and exact join |
| 361–363 | Repeat, worker constructor and missing-atom prerequisite rejection |
| 364–366 | Export lock, first hash and third directory rejection |
| 367–369 | Record lock, second hash and second directory rejection |
| 370–372 | Module third hash/directory and second old-code lock rejection |
| 373–375 | Registration lock/hash and message-pool allocation rejection |
| 376–377 | Managed registration and out-of-order direct constructor rejection |

## Qualification

Complete export, record, module, registration, message, index and startup
modules and the fixture compile with strict warnings. An unwrapped retained
consumer links actual initialization, lookup and message-reference providers
with no strong imports and only the existing optional weak getentropy probe.
Eleven provider controls remove all archive copies of the five constructor
modules, startup, index, hash, rwmutex, scheduler pool or atom provider before
requiring the expected rejection. Nonnative source comparisons preserve the
pinned implementation.

The corrected focused run passes 29 fixtures and three controls. The fresh
full SMP=2 guest passes all 303 fixtures and three controls, including all
18 new cases. Its 302 preceding retirement observations cover root generations
1–302 on reused ASID 18, with the same principal and no forced retirements.
The normal table fixture exits with 1232 released blocks,
0 remaining blocks, 2507524 bytes of requested heap peak and
1424 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 327 persisted
payloads, disjoint allocations and the exact reachable bitmap, leaving
36309 free 512-byte blocks. All 323 staged executable payloads
match their signed image hashes; 4 objects contain runtime store
state. Four serial-observation and seven rolling-deployment host tests also
pass. The manifest verifies 228 repository input hashes and records
hashes for 139 evidence files, preserving the failed qualification
separately from the passing export and guest runs.

Runtime counters observe the containing heap rather than every ERTS carrier
suballocation. Fixture heap/stack observations do not establish full-VM bounds.

The [first focused run](../../plans/evidence/erts-table-core/failed-qualification.json)
fails in the first table-core fixture after ten passing base fixtures. It faults
in `hash_get_info` at ELR `0x32a10`, FAR zero. The initial observer used allocator
type to identify tables; upstream fun tables use `ERTS_ALC_T_EXPORT_TABLE`, so it
counted their initialized hashes as export hashes and inspected the uninitialized
export array. The correction selects the family from actual constructor entry
and repeats qualification in a fresh export. Original commands, configuration,
fixture, patch/header/qualifier, signed descriptor/build identity, serial/result
and disassembly captures remain separate from the corrected run.

The campaign preselects a 128 MiB disk from the preceding 112 MiB image's
24125 free 512-byte blocks. Production defaults, extent selection and persistent
format are unchanged. The existing 256-slot/CQ policy, 5000 ms sample age,
180-second boot and original 60-second transition-plus-fixture deadlines remain
unchanged. No kernel, service, Rust ownership or runtime ABI changes are included.

Successive signed generations of `c-runtime-campaign` use the existing receipt-
owned agent and immutable cache. Each successor requires a preceding exact-root/
principal kernel retirement completion observation. These are controlled-fixture
observations; the real owner independently enforces retirement before launch.
The final owner stays with the agent until guest shutdown. This qualifies a
sequential workload, not 303 concurrently desired domains; ordinary principal-
scoped adaptive heap history is shared.

The [guest result](../../plans/evidence/erts-table-core/guest-result.json),
[configure result](../../plans/evidence/erts-table-core/configure-result.json),
[disk inspection](../../plans/evidence/erts-table-core/disk-inspection.json) and
[reproduction](../../plans/evidence/erts-table-core/reproduction.json) retain
artifact identities and diagnostics.

Success emits INFO `erts.startup.tables`; independent capture and file/network
sinks remain open. The [contract](../../reference/erts-table-core.md) and
[acceptance](../../plans/erlang-m5-table-core.md) retain scope. Active table
mutation, live registration, scheduler pool consumption, message delivery,
BIF/driver and interpreter initialization, BEAM execution, managed scheduling
and orderly OTP shutdown remain open.
