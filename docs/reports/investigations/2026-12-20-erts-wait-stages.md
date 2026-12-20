# ERTS counter-deadline correction and wait stages — 2026-12-20

Checked kernel waits now retain one original hardware-counter deadline through
watchdog preparation and unrelated wakes. This corrects a deadline-preservation
defect, but does **not** resolve the intermittent timer-heavy workload failure:
three repeats of its unchanged image still produced one pass and two failures.

Bounded C samples separate about 0.5 ms of timeout rounding from about 1 ms of
backend excess. A subsequent kernel trace attributes most sampled backend excess
to the interval between the target deadline and timer selection. Interrupt
delivery versus work before selection remains unattributed. The trace-profile
workload itself failed its original 20-second deadline; its measurements do not
qualify service readiness or establish a latency bound.

## Correction and scope

The [declared plan](../../plans/erlang-m5-counter-deadline.md) fixes scope,
ownership and validation before the changed-kernel and diagnostic runs. The
[original plan snapshot](evidence/2026-12-20-erts-wait-stages/declared-counter-plan.md)
precedes the later sampling/trace extensions.

Previously, `try_block_until_with_constraint` captured a whole-millisecond
deadline, computed a later whole-millisecond remainder and rebased the watchdog
with `reset_after`. Fractional-millisecond information could be lost in either
direction, moving the watchdog and allowing an inner expiration before an
enclosing precise C deadline. The
[source-backed arithmetic examples](evidence/2026-12-20-erts-wait-stages/model.json)
illustrate this defect independently of execution overhead; they are not latency
measurements.

The wait now captures `deadline_after` once and uses that counter value in every
expiration check and `prepare_watchdog_at`. Existing source registration,
readiness rechecks, exact generation/sponsor, admission errors, IRQ policy and
cancellation ownership remain in place. Actual dispatch can occur later than
the target. Public millisecond units, syscall registers, runtime ABI, timer
budgets, policy and the separate minimum-duration sleep contract are unchanged.

An owning-node regression prepares past-zero and far-future deadlines unchanged,
then reconciles the original private sponsor only after cancellation-handle
release. It verifies caller IRQ state and disposal context. Existing timer,
observer, admission, cancellation and scheduler regressions remain active.

## Unchanged budgets and separate outcomes

All timer-heavy runs retain four monitored workers, 3,000 UTC reads and 2-ms
receive waits per worker, GC every 100 iterations, a 6,500-ms idle phase, one
20,000-ms application deadline and a 30,000-ms boot watchdog. Successful
diagnostic runs correlate exact worker exits with native process-local cleanup
and init's normal boot-worker completion. Signed replacement remains forced and
unacknowledged, followed by a successful C successor; orderly native shutdown
is still unqualified.

| Corrected-kernel profile | Outcome | Application elapsed | Mean receive wait across workers |
| --- | --- | ---: | ---: |
| Original timer-heavy image, repeat 1 | Ready | Not instrumented | Not instrumented |
| Same image, repeats 2 and 3 | **Failed: `clock_worker_timeout`** | Original deadline failure | Not instrumented |
| Receive/query diagnostic, one scheduler | Ready | 19,821 ms | 4.360–4.370 ms |
| Receive/query diagnostic, two schedulers | Ready | 19,833 ms | 4.328–4.355 ms |
| Added C event samples, one scheduler | Ready | 19,872 ms | 4.379–4.390 ms |
| Added C event samples, two schedulers | Ready | 19,845 ms | 4.347–4.361 ms |
| Added kernel trace, two schedulers | **Failed: `timer_probe_timeout`** | 20,000 ms | 4.391–4.410 ms at latest checkpoints |

The original-heavy failures and trace failure again remove the default logger
handler while reporting application failure. Checkpoint counts on failed runs
are lower bounds, not exact final iteration counts. None of the passing repeats
closes that incident, the earlier startup-rollback incident, sustained pressure
or general VM shutdown. Earlier failed captures in the
[continuation](2026-12-19-erts-continuation.md) and
[receive-wait investigation](2026-12-19-erts-timer-latency.md) remain unchanged.

## Short-event argument and duration samples

The optional C probe records positive event requests up to 10 ms in a fixed
128-slot atomic ring, capped at 65,536 attempts. Each writer makes one
best-effort claim without allocation or retry. Two additional monotonic reads
bracket the existing C ABI call. Only the startup/poller reports snapshots,
once per clock publication and outside ERTS locks/progress participation.
Ready hints and unavailable slots are separate from deadline-duration sums.

These are short native event calls across the cohort, without individual Erlang
process attribution. Ten disjoint active windows per run yield:

| Scheduler profile | Deadline samples | Ready hints | Requested mean | Rounded mean | C ABI duration mean | Rounding excess | Backend excess |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| One | 1,280 | 0 | 1.769 ms | 2.263 ms | 3.261 ms | 0.494 ms | 0.997 ms |
| Two | 1,274 | 6 | 1.937 ms | 2.440 ms | 3.483 ms | 0.504 ms | 1.043 ms |

The selected windows report no unavailable slots or cap exhaustion. Unsampled
intervals remain unobserved. Backend duration includes ABI/syscall execution,
kernel work, waiting, resumption, cancellation and ending-clock observation.
The two extra reads and record publication perturb execution. Rounding retains
the existing ceiling conversion; no unit change, spin or shorter polling loop
was introduced.

## Kernel stages from the failed trace run

The existing 16,384-slot scheduler ring records short private CQ entry/return,
counter frequency, watchdog preparation, park and timeout callback alongside
existing timer-selection and dispatch records. New hooks compile out of normal
kernels. The trace-only observer retains optional deadline data in its existing
actual-layout charged allocation; it adds no registration or timer. Hot paths
write atomic words without serial output.

After the runner observed the exact service domain abort, QMP stopped QEMU and
LLDB copied the symbol-sized ring through the existing private debugger endpoint.
The prior run state was restored. This happened after the workload verdict;
it proves neither cleanup nor quiescence. The stopped ring retained 16,384 of
401,510 records, with no uncommitted slots in that retained suffix. Older
records were overwritten. It yielded 714 complete service CQ episodes: 712
unambiguous deadline returns and two ready returns excluded from timing
attribution. Thread/generation/deadline identities match; incoming-TID dispatch
correlation stays within each complete live syscall episode, where that thread
cannot be recycled.

The captured counter rate is 62,500,000 Hz. The 712 deadline episodes have a
2.417-ms mean requested timeout and these observed phases:

| Interval | Mean | p95 | Maximum |
| --- | ---: | ---: | ---: |
| CQ entry → counter-deadline capture | 0.006 ms | 0.015 ms | 0.042 ms |
| Capture → watchdog/observer prepared | 0.022 ms | 0.033 ms | 0.049 ms |
| Prepared → park publication | 0.028 ms | 0.039 ms | 0.081 ms |
| Target deadline → timer selection | **0.787 ms** | 1.327 ms | 1.697 ms |
| Selection → timeout callback | 0.024 ms | 0.048 ms | 0.122 ms |
| Callback → first dispatch | 0.074 ms | 0.262 ms | 2.221 ms |
| First dispatch → CQ return | 0.100 ms | 0.132 ms | 0.200 ms |
| CQ elapsed beyond requested milliseconds | **0.991 ms** | 1.558 ms | 3.481 ms |

Preparation occurs inside the original timeout budget; adding it again to the
excess would double-count it. Stage percentiles/maxima come from different
episodes and must not be added. Dispatch is the scheduler's selection marker,
before the actual switch/resumption. Individual episodes remain in the
[analysis](evidence/2026-12-20-erts-wait-stages/kernel-trace-checker.json).

On AArch64, the generic timer uses the counter compare target directly and
reports one counter cycle as its resolution. No millisecond hardware clamp was
found in that backend. This inspection and the trace do not prove that QEMU,
the host scheduler or any particular IRQ-masked section causes the delay.
The next boundary is timer-interrupt entry and the path to selection, retaining
the same bounded tracing and original budgets. Performance tuning needs that
evidence first.

## Validation and artifact identities

- Before correction, after correction, and on final normal sources: **17 kernel
  groups pass**, two LPs, release, no network, 120-second runner budget. The
  final run includes the absolute-watchdog regression.
- **57 host lifecycle tests pass** (37 unit, 20 integration). An initial root
  invocation inherited `build-std` and failed with duplicate `core`; the
  documented invocation outside root configuration passes. This was a build
  configuration failure, not a native runtime incident.
- **22 clock-policy UBSan cases**, **nine wait-probe UBSan cases** including
  concurrent snapshots, and **ten trace arithmetic/identity/coverage controls**
  pass. Strict C syntax checks cover both diagnostic hooks. Timer analyses
  retain their original identity/histogram controls plus four window controls.
- The final normal two-scheduler campaign passes **12 fixtures and three
  controls**, plus twelve corrupted clock-verifier captures. Eleven clock
  publications span 13.058518 seconds. Workspace formatting, changed Python
  syntax and diff-whitespace checks pass.

| Artifact | SHA-256 |
| --- | --- |
| Original-heavy unsigned ELF | `258f54f6c53418e5977edccada1e14b3292f1e1d97a4053bcc82c1cc669e8dd7` |
| Event-sampling unsigned ELF, one scheduler | `92554953ea8394b85110f13cd80e39a15df7acc82e174d57f1fda4422f40b322` |
| Event-sampling unsigned ELF, two schedulers (also trace run) | `f9029c438b5414db7adab76f11537cb2a2430b9dbe130cc21ab898e8afa57814` |
| Final default unsigned ELF | `53bd69866210b9aa4e64c078343d87be3cf696591c583c57fdd6c6292796d69b` |
| Trace-profile kernel | `8dcce33b63e2f1dc9476ffdc32be3f805ea700291efe80fc5490c5d27ea58da3` |
| Final normal campaign kernel | `1b4662b139c16d739e945b44e6ce69dc53ff0aae4fca02aff464239bd43140fc` |
| Final kernel-test profile | `bb34482fd725048e1cd1f925d2b1be4bf059386f5bcaa9419b09595be898adf0` |

The final default unsigned ELF is byte-for-byte identical to the earlier default
image. Its diagnostics are disabled. Diagnostic/kernel profiles and their
separate failures are not merged into that successful campaign's verdict.

The [evidence directory](evidence/2026-12-20-erts-wait-stages/) preserves raw
serials, compressed exact build/run manifests, the compressed raw trace,
debugger diagnostics, verifier/host results, relevant source snapshots and a
SHA-256 ledger. [Validation metadata](evidence/2026-12-20-erts-wait-stages/validation.json)
records commands, source/artifact identities and each outcome. Gzip files use
ordinary gzip format; decompress manifests and trace alongside the corresponding
serial to inspect the exact inputs. The raw trace can be analyzed with the
snapshot analyzer's `analyze` function; full CLI replay additionally requires
the hash-matched kernel executable. Executables, complete generated source trees
and development credentials are not archived.

Native campaigns retain QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, 64-MiB
development disks and `erts_kernel.rs`. OTP remains pinned to
`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, picolibc to
`2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`. The five-second clock sample limit
and 1,250-ms refresh interval remain unchanged. M5 stays open.
