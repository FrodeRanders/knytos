# Common ERTS time initialization and finite native deadlines

2026-11-30, based on `76b9c8b7a4fbea64ed222a4d945b38a821977c83` plus source
and artifact identities in the
[manifest](../../plans/evidence/erts-time-core/summary.json).

The actual common `erts_init_time` and `erts_init_time_sup` now execute after
the integrated native early constructor. They prepare two timer preallocation
pools, the time mutex, correction rwmutex and initial correction mapping. The
outer common timer-resolution check precedes readiness publication. Finite
native poll waits now use the initialized ERTS clock and preserve the original
absolute deadline across unrelated source completions.

## Common state and retained ownership

The reviewed profile retains the upstream default: correction enabled and
multi-time-warp. The native OS counter still truthfully reports no corrected
hardware-clock facility. Real common code initializes its zero correction
coefficients and monotonic/system offset from the native clock pair. Startup
and a real worker exercise common monotonic, time-offset, timestamp and elapsed-
wall reads. No managed scheduler record, grace period or correction timer is
fabricated. Periodic correction/UTC refresh and scheduler timer wheels remain
open.

System metadata, the outer time constructor, supervisor and high-level timer
pools have separate preparation phases. Startup identity and fresh phases
precede mutation. Each accepted pool, lock, earlier graph and original backing
remains owned through terminal rejection. Rejection neither destroys a partial
graph nor runs finalizers or replays constructors. Snapshots are diagnostic
witnesses, not cancellation, reclamation or physical-retirement receipts.

Time-offset monitor publication/removal explicitly reject before accessing a
caller monitor. No subscriber is accepted. Empty offset notification work need
not enter the unstarted aux scheduler; an inconsistent nonempty graph rejects.
This removes no accepted delivery and supplies no placeholder process-signal
provider. Whole common modules compile, with nonnative branches preserved.
Actual monitor delivery remains a later VM integration gate.

## Finite waits and controls

The poll backend still belongs to startup and rejects managed progress data.
Finite waits reject before actual common time readiness. Once ready, each
iteration rounds up only the remaining ERTS interval to native milliseconds;
it never substitutes a raw OS-counter epoch. Backend timeout is rechecked on
the same ERTS axis. Source readiness, interruption, deadline expiry and rejected
waiting stay distinct. Timeout does not cancel an accepted timer; DEL and
source close retain their existing separate meanings.

The positive fixture creates three unselected timers that wake the real CQ
without satisfying selected interest. At least four backend waits use decreasing
remaining budgets under one 40 ms deadline. It also observes a selected timer,
an already expired deadline, an interrupt from the joined worker and injected
unstarted wait rejection. Rejection preserves output and accepted sources;
explicit source close cancels the retained long timer. The worker performs
64 common monotonic/timestamp read iterations and ends its pollset/TSE/payload
borrows through exact join.

| Cases | Qualified boundary |
| --- | --- |
| 266 | Actual time constructor, initial mapping, real worker clock reads, finite poll deadlines and explicit source cancellation |
| 267–269 | Repeat, worker and missing-early-prerequisite rejection |
| 270–271 | Injected unstarted first/second timer pool rejection, retaining the actual accepted prefix |
| 272–273 | Injected time-mutex/correction-rwmutex rejection after accepted pools |
| 274 | Direct supervisor initialization rejects outside the outer constructor phase |
| 275–276 | Monitor publication/removal reject before dereferencing even a NULL caller object |

Pool and lock injections exercise provider rejection before new admission;
they are not physical heap/mapping exhaustion or partial rollback tests.
Seven omission controls remove every copy of the requested provider and
require its exact missing-symbol diagnostic: outer time, supervisor, high-level
timer pools, actual preallocator, poll backend, integrated early entry and OS
monotonic clock. The unwrapped retained consumer has no strong imports; the
existing weak `getentropy` probe remains optional.

## Build investigation and qualification

The first complete build rejected the early pre-init consumer because new
metadata guards referenced `erts_thr_fatal_error`, supplied by a later common
stage. The [original diagnostic](../../plans/evidence/erts-time-core/initial-pre-init-link.txt),
[patch](../../plans/evidence/erts-time-core/initial-time-core.patch) and
[identities](../../plans/evidence/erts-time-core/initial-pre-init-link.json)
remain separate. Those early guards now use the real ethread fatal boundary,
available before common allocator initialization. Later time-core guards retain
the common bounded reporter. This is an ordering correction, not a success stub.

The first focused guest passed twelve cases before its worker-rejection
observer attempted the startup-only pollset query from a worker. The backend
correctly returned `EINVAL`; the fixture incorrectly expected `EAGAIN`, failed
its assertion and never emitted the required retention marker. The runner then
reached its unchanged 60-second observation deadline. The
[failed result](../../plans/evidence/erts-time-core/failed-prototype-result.json),
[serial](../../plans/evidence/erts-time-core/failed-prototype-serial.txt),
[fixture](../../plans/evidence/erts-time-core/prototype-worker-role-fixture.c) and
[diagnosis](../../plans/evidence/erts-time-core/prototype-worker-role.json)
remain separate. The corrected observer requires role rejection and unchanged
output; it does not give a worker startup-only access.

A subsequent build exposed diagnostic truncation in the older check-I/O SDK
omission control: LLD failed the link but stopped after twenty errors before the
required pollset symbol appeared. The
[original diagnostic](../../plans/evidence/erts-time-core/check-io-omission-diagnostic-limit.txt)
and [identity](../../plans/evidence/erts-time-core/check-io-omission-diagnostic-limit.json)
remain separate. The control now requests all linker diagnostics while still
requiring its exact missing-provider error. This changes neither runtime
behavior nor admission.

The corrected focused guest passes **22 fixtures and three controls**. It uses
the same common runtime sources with the test-only role correction after the
prototype preflight. Both fixture identities are captured in the
[fixture record](../../plans/evidence/erts-time-core/prototype-fixture-identities.json).
Final acceptance uses a fresh export with matching strict-preflight and guest
fixture sources.

The unfiltered campaign passes **202 signed fixtures and three controls**.
All **229 persisted payloads**, their hashes, disjoint allocations and the exact
reachable bitmap verify, leaving **9699 free 512-byte blocks**. The positive
time-core case releases 171 C heap blocks with zero remaining, peak requested
bytes 675003 and sampled stack use 976 bytes. These are C ABI allocation and
sampled-stack observations; internal pools may consume existing ERTS carriers.
They do not establish physical retirement.

Four serial-observation host tests pass. Strict whole-module/fixture compilation,
seven new provider omissions and all earlier build controls pass. The final
export's 107 configuration input identities match the working tree; the combined
acceptance manifest verifies all 198 input identities.

The [guest result](../../plans/evidence/erts-time-core/guest-result.json),
[configure result](../../plans/evidence/erts-time-core/configure-result.json),
[disk inspection](../../plans/evidence/erts-time-core/disk-inspection.json) and
[reproduction](../../plans/evidence/erts-time-core/reproduction.json) retain
acceptance evidence. Presigning build identities and executed signed ELF hashes
are separate. The full campaign uses one fresh AArch64 QEMU SMP=2 guest, the
existing explicit 64 MiB disk and reviewed 256-slot/3072-ordinary-CQ policy.
Clock sample age remains 5000 ms, boot deadline 180 seconds and case deadline
60 seconds. No Rust, kernel, runtime ABI, object-store format or admission
policy implementation changes are included.

Success emits INFO `erts.startup.time`. Independent capture and file/network
sinks remain open. The [time-core contract](../../reference/erts-time-core.md),
[M5 acceptance step](../../plans/erlang-m5-time-core.md) and existing C18 row
retain scope. Remaining gates include managed participants, timer wheels,
periodic correction/refresh, time-offset monitors, driver dispatch, whole
emulator link/boot, authenticated BEAM modules and coordinated halt.

The new [lifecycle contract](../../reference/erts-lifecycle.md) also records the
user's shutdown requirement: feed native authenticated shutdown into OTP's
orderly stop sequence without Unix signal emulation, preserve its original
reason/deadline and acknowledge only after confirmed drain and exact joins.
The C reason/deadline observation/retention and official ERTS stop bridge remain
unimplemented; clock initialization does not close that gate.
