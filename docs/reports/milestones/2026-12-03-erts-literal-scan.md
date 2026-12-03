# M5 bounded literal-reference scan qualification — 2026-12-03

The complete actual `beam_bif_load.c` now supplies the two bounded literal scan
helpers and an actual missing-module lookup on native Knytos. The source fix
skips absent heap/stack/register ranges before pointer arithmetic and accounts
for scanned argument registers in the maximum reduction estimate. The real
empty-process constructor supplies those absent ranges; this is a shared source
correction, without whole nonnative-runtime qualification.

The fixture checks the actual global empty-tuple literal against empty,
exception, heap, plain-fragment and borrowed-register inputs. A 400-word tuple
heap plus 255 argument slots charges two reductions; the previous estimate omits
the register slots and predicts one. Literal references are toggled in valid
caller-owned terms to check both outcomes. No GC executes. The actual upstream
exception-clear behavior is checked independently. Actual lookup of `erlang` in
the empty module table returns false and charges one reduction.

The native lifecycle constructor, request-limit accessors, active-old-code scan,
release block/unblock, literal collection and pending-purge suspension reject
before entering unqualified managed ownership. Constructor, block and collection
rejections are exercised; the remaining gates are source-reviewed. No fabricated
module, Process, literal area, scheduler identity or opcode table is introduced.
The [contract](../../reference/erts-literal-scan.md) retains the exact scope and
remaining work.

Seven new cases cover normal scans and exact worker join, fragment-allocation
rejection, unsupported release blocking/collection/constructor, worker blocking
rejection and worker terminal retention. A single containing owner retains actual
Process/fragment storage, caller heap/register borrows, main lock and complete
worker/TSE/join/timer prefixes through terminal abort. Successful exact join
precedes actual pseudo-process cleanup of known plain fragments and locks.
This adds no generic off-heap/NIF, literal, physical or full-VM cleanup authority.

The complete provider and fixture compile with strict warnings. An unwrapped
retained scan/Process/heap consumer links with no strong imports; only optional
weak getentropy remains. Five omission controls remove every copy of the
literal-scan, heap utility, Process, atom or allocator provider and require
failure. Exact patch reapplication reconstructs the complete source and Make
template; [reconstruction](../../plans/evidence/erts-literal-scan/source-rebuild-result.json)
records before/after hashes. Shared corrections intentionally affect nonnative
behavior; no nonnative preservation or whole nonnative-runtime claim is made.

The focused SMP=2 rolling guest passes 18 fixtures and three
controls. The fresh full rolling guest passes all 428 fixtures
and three controls, including all seven new cases. Its
427 preceding exact-root retirement observations
cover successive generations on reused ASID 18 and principal
`0x854daa00ca05d5a7`, without forced retirement or lifecycle acknowledgement.
These are fixture-domain receipts, not full-VM shutdown proof. The normal scan
fixture exits with 1237 released blocks,
0 remaining blocks, 2508696 bytes of requested
heap peak and 1984 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 452
persisted payloads, disjoint allocations and the exact reachable bitmap,
leaving 116607 free 512-byte blocks. All
448 staged executable payloads match their signed image
hashes; 4 objects contain runtime store state. The
campaign preselects a 256 MiB disk for the growing signed image set; the prior
224 MiB campaign left 60616 free blocks. This is finite campaign capacity
planning, not an accepted object-store extent-selection defect. The 256-slot/CQ
policy, signed time grants, 5000 ms clock sample age, 180-second boot and original
60-second transition-plus-fixture deadlines remain unchanged. Production
defaults and storage formats are unchanged.

Four serial-observation and seven rolling-deployment host tests pass. The
manifest verifies 267 repository input hashes and records
88 evidence-file hashes; the frozen export contains 174
input identities.

The retained `init_emulator` dependency probe still fails linkage with
10 unresolved symbols, compared with
17 without the new archive in the same
export. Seven names resolve and none are added. This includes two real scan
helpers, the missing-module query, the provider's literal-area atomic storage,
and three explicit rejection gates for release blocking, literal GC and
pending-purge suspension. Resolving a gate or retaining BSS is not successful
managed-operation execution. These are dependency inventories, not readiness
measurements. The [probe](../../plans/evidence/erts-literal-scan/interpreter-probe-result.json)
retains both commands and expected failure diagnostics.

The [manifest](../../plans/evidence/erts-literal-scan/summary.json) and
[reproduction commands](../../plans/evidence/erts-literal-scan/reproduction.json)
retain source/artifact identities and durable run diagnostics. INFO
`erts.literal.scan` is observed once through common-console framing. Independent
log capture/subscriptions and file/network sinks remain open. Managed scheduling,
code lifecycle/collector/GC, interpreter initialization, first authenticated
BEAM execution and orderly OTP shutdown remain open.
