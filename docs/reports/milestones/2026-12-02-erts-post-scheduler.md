# Native post-scheduler initialization

2026-12-02 (Europe/Stockholm; guest records use UTC), based on
`95e728ec` plus source and artifact identities in the
[manifest](../../plans/evidence/erts-post-scheduler/summary.json).

Native `erl_init` and signed fixtures now share the next complete common
startup sequence: late time setup, CPU topology initialization, GC
initialization, late allocator setup and heap-minimum normalization. The
sequence requires the completed idle scheduler layout and an unregistered
progress cohort. It creates no scheduler identity, managed participant or
Erlang process.

## Constructors and retained graph

Common late time setup calls the existing native hook: the 64-bit counter needs
no wrap extender, and no refresh producer is installed. The pinned common late
allocator hook is empty.

Actual CPU topology setup prepares its rwlock and scheduler map. Binding stays
disabled, with both binding IDs -1. The early unknown-CPU fallback remains;
there is no reader map, one empty counter-group map and its actual unused
flexible-counter callback with a null argument. The callback is inspected,
never invoked. Failed callback/map allocation can retain a held lock and private
callback backing before publication. Captured accepted-block counts distinguish
that prefix from an empty published list.

Actual GC setup constructs the common Fibonacci/20-percent heap-size table,
normal/dirty zero statistics, dirty-GC mutex and scheduler-specific request
pool. Tests inspect the immutable table through every boundary and both
supported offsets, including the final valid entry. Native lookup validates
readiness, offset and upper bound before touching the table. Controlled minima
234 and 235 both normalize to 376 through the actual common lookup. No process
heap allocation, garbage collection or statistics request runs.

One native worker reads the published table with scheduler TSD still null and
returns through exact join. Startup snapshots, global progress and the idle
scheduler layout remain unchanged. The complete experiment retains its pending
timer, worker/events, arguments and all accepted constructor backing until
confirmed close/join or terminal abort. No partial cleanup or replay is added.

| Cases | Qualification boundary |
| --- | --- |
| 315 | Complete sequence, actual idle maps/statistics/pool, heap normalization and all table boundaries; exact worker join |
| 316–317 | Repeat and worker rejection; worker retains its TSE and exact ASID abort witness |
| 318 | Missing scheduler layout rejects before mutation |
| 319–320 | Direct out-of-order topology/GC entry rejects |
| 321–322 | Topology rwlock and scheduler-map rejection; accepted lock retained |
| 323–324 | Callback and group-map rejection; the latter retains private callback backing |
| 325–326 | Dirty-GC mutex and request-pool rejection retain the earlier table/statistics/map graph |
| 327–328 | Unsupported heap offset and one-past-last result reject before table access |
| 329 | Managed registration remains rejected after publication |

Fault wrappers inject at actual allocator/mutex status boundaries. These are
constructor-admission controls, not physical heap exhaustion or real GC tests.
Snapshots take no locks and read only initialized fields, including failure
while the constructor retains its topology lock. C/runtime allocation counters
observe the containing heap rather than every ERTS carrier or physical object.

## Qualification

Complete initialization, CPU-topology and GC modules and the fixture compile
with strict warnings. Nonnative preprocessing preserves the pinned behavior.
An unwrapped retained consumer links with no strong imports and only the existing
optional weak getentropy probe. Nine provider controls remove all archive copies
of initialization, GC, topology, common/platform late time, late allocation,
preallocation, rwmutex or mutex members before requiring the expected rejection.

The focused rolling guest passes 26 fixtures and three controls, including all
fifteen new cases. A fresh unfiltered SMP=2 guest passes all 255 fixtures and
three controls with the same frozen export. The 254 preceding kernel retirement
records carry root generations 1–254; every launch reuses ASID 18 with the same
nonzero principal. All records report `acknowledged=false forced=false` for
these already exited/aborted fixture domains. This is not cooperative OTP
shutdown qualification.

Read-only disk inspection verifies all 279 persisted payloads, disjoint
allocations and the exact reachable bitmap, leaving 24082 free 512-byte blocks.
Every staged image matches its complete signed payload hash at its expected
cache object ID. The successful post-scheduler case releases 1213 C/runtime
blocks with zero remaining, a requested heap peak of 1848176 bytes and a
1104-byte sampled stack. These are containing-runtime observations, not ERTS
suballocator or worst-case stack proofs. Four serial observer tests and seven
rolling observer tests pass. The manifest verifies 216 input hashes and 101
evidence hashes.

The full campaign uses successive signed generations of `c-runtime-campaign`,
with the existing receipt-owned agent retirement and immutable digest-keyed
cache. Each successor requires the preceding exact-root/principal kernel
completion observation. This is controlled-fixture evidence; the real owner
independently enforces retirement before launch. The final owner stays with the
agent until guest shutdown. This qualifies a sequential workload, not 255
concurrently desired owners. Normal principal-scoped adaptive heap history is
shared; each fixture retains its signed stack/thread/grant limits.

The existing 96 MiB disk, 256 deployment slots, ordinary/total CQ policy,
5000 ms clock sample age, 180-second boot and original 60-second transition-plus-
fixture deadlines remain unchanged. No kernel, service, Rust runtime ownership,
resource-policy, persistent-format or ABI implementation changes are included.

The [guest result](../../plans/evidence/erts-post-scheduler/guest-result.json),
[configure result](../../plans/evidence/erts-post-scheduler/configure-result.json),
[disk inspection](../../plans/evidence/erts-post-scheduler/disk-inspection.json) and
[reproduction](../../plans/evidence/erts-post-scheduler/reproduction.json) retain
artifact identities and diagnostics.

Success emits INFO `erts.startup.post`; independent capture and file/network
sinks remain open. The [contract](../../reference/erts-post-scheduler.md) and
[acceptance](../../plans/erlang-m5-post-scheduler.md) retain the scope. Scheduler
execution, CPU discovery/binding, active GC/statistics, managed callbacks,
atom/emulator startup, BEAM execution, periodic clock refresh and native orderly
OTP shutdown remain open.
