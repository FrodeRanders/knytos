# M5 code-lifecycle metadata qualification — 2026-12-03

The complete actual `beam_bif_load.c` and `export.c` now qualify literal-release
and purge metadata construction. A native once-only startup wrapper checks real
code/BIF/trace prerequisites, one scheduler and absent managed participants.
Its attempt fence precedes constructor mutation; completed metadata is published
with release/acquire ordering.

The upstream constructor creates two mutexes, an aligned scheduler counter array,
two real exports and empty release/purge state with default ten-slot vectors.
The actual counter pairs start at one; both collector/purger Process pointers
remain NULL. An extension of the existing export owner admits exactly the wait
and pending-purge metadata MFAs, once and in order, then closes. Actual staged
allocation, shared fun literals and hash/index ownership are retained. General
startup/worker export creation remains rejected; worker rejection precedes
non-atomic state reads.

The real request-limit getter and atomic exchange setter execute on startup and
a worker. Valid exchanges return the prior value; invalid limits preserve the
current value. Early reads/writes reject before access. This qualifies metadata,
not live request admission or managed scheduling. Direct underlying constructor
entry remains rejected outside the wrapper, preserving the earlier direct-entry
control.

Fifteen cases cover normal exact join, repeat/worker entry, missing trace and
invalid-limit preflight, both lock failures, counter backing and both export
allocation failures, early access, worker terminal retention and closed export
rejection on startup and worker. Completed-prefix snapshots read no uninitialized
vector elements and acquire no constructor locks. The complete runtime graph,
original backing and worker/TSE/join/timer owners survive terminal rejection
without replay or failing-stack cleanup. Exact join ends normal borrows before
existing C plain-backing disposal; no generic lock/export/literal or physical
cleanup is qualified.

The first export attempt stopped at generated-consumer compilation because
`beam_load.h` was omitted, leaving the request-limit declarations unavailable.
Provider and fixture strict compilation had passed; no guest launched. The
[original diagnostic](../../plans/evidence/erts-code-lifecycle/configure-failed-consumer.txt),
[consumer](../../plans/evidence/erts-code-lifecycle/configure-failed-consumer.c) and
[failed-attempt identities](../../plans/evidence/erts-code-lifecycle/configure-failed-result.json)
are retained separately. The consumer now includes the actual declaring header;
all qualification below uses a fresh export.

The complete providers, generated consumer and fixture compile with strict
warnings. The retained constructor/accessor consumer links with no strong
imports; only optional weak getentropy remains. Five provider controls remove
every copy of the constructor, export, allocator, atom or trace provider and
require the corresponding unresolved symbol. The new native extension preserves
nonnative preprocessing against the preceding shared scanner correction;
[reconstruction](../../plans/evidence/erts-code-lifecycle/source-rebuild-result.json)
reapplies the exact declared patch to reproduce both complete providers and the
Make template. The earlier shared scanner correction remains intentional; this
is not whole nonnative-runtime qualification.

The focused SMP=2 rolling guest passes 26 fixtures and three
controls. The fresh full rolling guest passes all 443 fixtures
and three controls, including all fifteen new cases. Its
442 preceding exact-root retirement observations
cover successive generations on reused ASID 18 and principal
`0x854daa00ca05d5a7`, without forced retirement or lifecycle acknowledgement.
These are fixture-domain receipts, not full-VM shutdown proof. The normal
constructor fixture exits with 1239 released blocks,
0 remaining blocks, 2508902 bytes of requested
heap peak and 1936 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 467
persisted payloads, disjoint allocations and the exact reachable bitmap,
leaving 98474 free 512-byte blocks. All
463 staged executable payloads match their signed image
hashes; 4 objects contain runtime store state. The
campaign retains its preselected 256 MiB disk; the preceding campaign left
116607 free blocks. The 256-slot/CQ policy, signed time grants, 5000 ms clock
sample age, 180-second boot and original 60-second transition-plus-fixture
deadlines remain unchanged. Production defaults and storage formats are unchanged.

Four serial-observation and seven rolling-deployment host tests pass. The
manifest verifies 271 repository input hashes and records
133 evidence-file hashes; the passing frozen export
contains 178 input identities. Failed-export identities remain separate from
those passing inputs.

The retained `init_emulator` dependency probe still fails linkage with
10 unresolved symbols. Same-export archive
selection produces 10 unresolved symbols
without the new archive, resolving 0 previous
names and adding 0. The complete providers already
appear in preceding archives from this export, so this is an archive-selection
inventory, not an isolated source-change delta or an execution/readiness measure.
The [probe](../../plans/evidence/erts-code-lifecycle/interpreter-probe-result.json)
retains both commands and expected failure diagnostics.

The [contract](../../reference/erts-code-lifecycle.md),
[manifest](../../plans/evidence/erts-code-lifecycle/summary.json) and
[reproduction commands](../../plans/evidence/erts-code-lifecycle/reproduction.json)
define the bounded qualification. INFO `erts.code.lifecycle` is observed through
common-console framing. Managed purger/collector startup, literal GC/block-token
ownership, active code publication/reclamation, full interpreter/BEAM boot,
independent log sinks and orderly OTP shutdown remain open.
