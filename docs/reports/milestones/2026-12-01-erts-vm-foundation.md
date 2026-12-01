# Native ERTS pre-scheduler VM foundation

2026-12-01, based on `61fef0cfea9daefcb6650c1b9f75eb635c9da4f1` plus source
and artifact identities in the [manifest](../../plans/evidence/erts-vm-foundation/summary.json).

The native `erl_init` now shares a guarded foundation entry with the C
qualification consumer. It executes the actual global literal constructor,
monitor/link layout setup, reference/unique counter initialization,
process-signal constant checks and common time construction. This advances
actual VM startup without creating a process, managed participant or scheduler.

## Constructors and retained graph

Startup must complete integrated early initialization and enter foundation
before any component or common time construction has started. The foundation
fence records entry before each constructor; literal and unique components
retain finer preparation phases and reference owner/hash/lock counts. Every
accepted chunk, table, lock, pending timer and original backing stays owned
through terminal failure. No partial cleanup, replay or finalizers are authorized.
Detailed snapshots are startup-only and confer no reclamation authority.

The native reference seed uses the actual published UTC clock instead of an
unavailable gettimeofday API. Its seconds/microseconds arithmetic remains
upstream code. A stale/invalid source retains the accepted prefix through abort.
The seed is not entropy or a guarantee of reference identity across domains,
node creation or restart.

The positive case verifies the actual tagged empty tuple in its 65536-word
initial region, then builds a plain tagged integer tuple in a second chunk using
the unchanged requested-size-plus-512 expansion rule. No off-heap resource is
transferred. Two real native workers generate 256 ordinary reference arrays,
raw unique values and raw monotonic values. The test checks pairwise uniqueness
and each worker's monotonic sequence, with exact joins ending all borrows.
These are raw identifier prerequisites, not Erlang BIF/process execution.

The opt monitor/link constructor performs upstream layout initialization, and
the signal constructor checks constants. Successful execution does not implement
monitor operations, message delivery or Unix signals. The actual common time
constructor follows these four calls, with no scheduler record substituted.

| Cases | Qualification boundary |
| --- | --- |
| 277 | Tagged empty tuple, real literal growth, concurrent raw identifiers, shared time prefix and exact joins |
| 278–279 | Repeat and worker rejection; worker retains its TSE and exact ASID abort witness |
| 280–281 | Injected unstarted literal mutex/chunk allocation failure |
| 282–284 | Injected reference owner allocation, second hash and second rwmutex failure, preserving accepted earlier tables/locks |
| 285–286 | Time-first and missing-early-prerequisite rejection before foundation mutation |

Allocation injections exercise real statusless allocator-fatal boundaries
before new admission; lock/hash injections reject before their selected provider.
They do not simulate physical heap/mapping exhaustion or partial rollback.
C ABI heap observations do not count every suballocation inside ERTS carriers.

## Build and execution record

Whole touched modules and fixture compile under strict warnings. Nonnative
preprocessing preserves the pinned branches. An unwrapped retained consumer
links actual providers, with no strong imports and only the existing optional
weak getentropy probe. Seven omissions remove every archive copy and require
the named missing literal, monitor/link, unique, signal, coordinator, time or
hash provider.

Initial staging rejected the generated diff because the pinned global literal
source has no final newline. The [staging record](../../plans/evidence/erts-vm-foundation/initial-staging.json)
and original logs remain separate. The generator now emits the standard marker
and zero-fuzz staging succeeds. Original malformed patch bytes are unavailable;
accepted patch identities and nonnative checks describe the final source.
A separate-object allocation boundary makes the literal rejection control
interpose the actual call rather than an internally resolved reference.

The focused prototype passed 21 fixtures and three controls. After that run,
explicit ready/go/done/finish gates were added so both workers remain admitted
and alive through the identifier-generation cohort. The first full run then
aborted in case 277: both workers shared `go` and `finish` events, violating the
native event's one-waiter contract. The adapter reported `event operation failed`,
the exact ASID 34 aborted, and the runner reached its original 60-second
observation deadline. The [failure capture](../../plans/evidence/erts-vm-foundation/failed-cohort.json)
retains the source, serial, result and export identities separately.

Each worker now owns its own four gates; only startup waits on each ready/done
event and only that worker waits on its go/finish events. Native runtime source,
event semantics, limits and deadlines are unchanged. The
[fixture identities](../../plans/evidence/erts-vm-foundation/prototype-fixture-identities.json)
distinguish the ungated prototype, failed shared gates and corrected fixture.
The corrected focused repeat passed all 21 fixtures and three controls before
the final unfiltered run.

The final unfiltered campaign passed all 212 fixtures and three controls. All
239 persisted payload hashes, disjoint allocations and the exact reachable
bitmap verify, leaving 34203 free 512-byte blocks. The normal foundation case
joined both workers and exited with 176 released C heap blocks, zero remaining,
1789840-byte heap peak and 880-byte sampled startup stack. These C ABI counters
do not establish physical domain retirement. Four serial-observation host tests
also pass. The manifest verifies 202 input identities and 97 evidence files.

The full campaign uses one fresh AArch64 QEMU SMP=2 guest and a preselected
80 MiB disk. The previous 64 MiB image had only 9699 free 512-byte blocks, and
ten additional images would consume most of that margin. This is measured
campaign volume growth, not an object-store extent-selection workaround.
Production defaults, the object-store format, 256-slot/CQ campaign policy,
5000 ms clock sample age, 180-second boot and 60-second case deadlines remain
unchanged. No Rust, kernel or runtime ABI implementation changes are included.

The [guest result](../../plans/evidence/erts-vm-foundation/guest-result.json),
[configure result](../../plans/evidence/erts-vm-foundation/configure-result.json),
[disk inspection](../../plans/evidence/erts-vm-foundation/disk-inspection.json) and
[reproduction](../../plans/evidence/erts-vm-foundation/reproduction.json) retain
acceptance evidence. Presigning and executed signed ELF hashes are separate.

Success emits INFO `erts.startup.foundation`; independent capture and file/network
sinks remain open. The [contract](../../reference/erts-vm-foundation.md),
[M5 step](../../plans/erlang-m5-vm-foundation.md) and existing C18 row retain
scope. Process and atom tables, scheduler initialization/managed publication,
monitor/message operations, periodic correction/refresh, full VM/BEAM execution
and the native orderly shutdown bridge remain open.
