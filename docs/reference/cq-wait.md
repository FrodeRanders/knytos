# Checked completion-queue wait

Runtime ABI 4 has one CQ wait: syscall 88 (`CqWaitChecked`) and SDK
`cq_wait_checked(timeout: Option<u64>, cq)`. Unchecked 12/42, `cq_wait`,
`cq_wait_timeout`, `wait_on_cq` and `wait_on_cq_timeout` are removed. Their
ignored `min_complete` parameter and boolean timeout/admission fallback are gone.
Rebuild/re-sign all variants; ABI 1/2/3 requirements reject on ABI 4 nodes.

| Register | AArch64 | x86_64 | Contract |
| --- | --- | --- | --- |
| Input timeout | x1 | rdi | Milliseconds for a finite wait; zero for event-only |
| Input queue | x2 | rsi | Exact u32 queue ID |
| Input timed flag | x3 | rdx | 1: finite timeout, 0: event-only |
| Output count | x0 | rax | Pending ring entries; zero can still mean a peer/endpoint wake |
| Output status | x1 | rdi | 0 readiness, 1 deadline, 2 invalid queue/request, 3 admission rejection |

There is no timeout sentinel. Some(u64::MAX) remains a finite request; None
encodes timeout zero/flag zero. Invalid flag, a nonzero event-only timeout or
wide queue rejects before registration. The safe runtime `knytos_rt::cq::wait`
returns `WaitOutcome::{Ready, Deadline}` or `WaitError::{AdmissionRejected,
InvalidQueueOrRequest, InvalidStatus}`. An event-only deadline status is invalid.

The kernel captures its exact CQ list identity, flushes backlog, and registers
an owning source subscription. Finite waiting uses the existing checked scheduler
absolute deadline/watchdog loop; unrelated wakes recheck and repark with the
remaining budget. It cancels unused interests and revalidates queue identity
before consuming a work generation. No ring occupancy threshold, one-wake timer
adapter or uncharged legacy watchdog remains. Producer and outer IRQ/context
qualification remains as published; reusing this helper is not a universal
allocator/IRQ proof.

The checked scheduler captures one hardware-counter deadline and gives that
unchanged value to `prepare_watchdog_at`. Storage preparation, source registration
and unrelated wakes cannot rebuild the target from a later millisecond
remainder. It rechecks expiry after preparation and deferred delivery while
preserving the caller's IRQ policy. Actual delivery/resumption may occur later
than the target. Public request units remain milliseconds; scheduler sleep keeps
its separate minimum-duration relative contract.

Waiter entry preparation runs outside the completion registry. Publication
matches the prepared original list and captured `CqInterest` before checking
readiness and linking under that registry. Ready/full/stale preparation remains
owned until post-guard disposal. See the
[source-preparation audit](../reports/audits/2026-10-15-waiter-source-preparation.md).

[`completion/delivery/readiness.rs`](../../crates/catten/src/completion/delivery/readiness.rs)
groups the captured interest, registration, checked wait, explicit wake and
detached notification paths beneath the CQ payload owner. Queue generation,
consumed cursor and source fields are private to that owner and its children;
the captured interest's identity is private to readiness. Existing kernel/SDK
entry points remain reexported through `completion`. Completion-family fixtures
borrow the original admitted source through a read-only accessor. Deadline,
admission, exact-source checks and post-guard notification order are unchanged.
See the [refactoring evidence](../reports/audits/2026-10-25-refactoring-cq-readiness.md).

Readiness is a hint, not result observation, attachment adoption or physical
quiescence. Preserve every pending operation and borrowed buffer on timeout or
rejection. `knytos_services::reactor::wait` gives ordinary reference reactors a
shared explicit policy: log and abort the domain on wait rejection. It cannot
spin, invent a protocol clock tick or replay an accepted request. Grant control
and security fixtures retain their specialized bounded admission policy.
Its timer-backed `sleep_ms` pause also aborts on submission/wait rejection or
non-successful timer completion; failed pause admission cannot create a hot
retry loop. The buffer-free timer retains its existing owned cancellation/close
policy, and the caller's pending transaction remains live through domain abort.
Controller idle waits are event-only: both bound endpoints and kernel lifecycle
publication signal their default CQ.

The [C runtime](../../ports/libc/README.md) exposes a single-consumer borrowed
CQ-zero wait and explicit wake. Its C statuses retain deadline, admission,
invalid request and lifecycle shutdown separately; it checks lifecycle before
and after the checked wait. The [AtomVM adapter](../../ports/atomvm/README.md)
keeps its absolute VM timer expiry across readiness, rounds fractional
remaining milliseconds up and aborts on rejected wait admission. The
default profile runs a single scheduler. In the opt-in native scheduler
profile, the elected poller consumes a retained VM hint by rescanning
before parking. A hint after arming posts a CQ zero generation. The
kernel posts its lifecycle notification to CQ zero independently.

The AtomVM adapter bounds the proposed relative duration against a fresh
monotonic sample before returning nanoseconds to the VM. The pinned scheduler
adds that duration to its earlier sample, so a successful conversion also
ensures the absolute expiry fits. The adapter aborts on overflow before the
timer is queued.

The opt-in [C worker profile](../../ports/libc/README.md#restricted-native-worker-profile)
uses one private launch CQ per roster slot. A slot's wake may be observed by
a later occupant, so callbacks publish and recheck their own synchronized
predicate and carry one total deadline across hints. The startup reactor
uses CQ zero through the startup-only wrapper. The native scheduler
wrapper permits the elected participant to borrow the same guarded
cursor. The kernel wakes only CQ zero for lifecycle. Event-only waits
on a private queue require a terminal wake path. AtomVM's elected
reactor observes lifecycle and initiates the wake of its peers. Join
the retained thread generation to observe worker termination.

A C mutex registers contention while observing the owner under its state
guard. Condition wait registers the participant under the condition guard
before releasing the application mutex. Unlock and condition signal release
their metadata guards before issuing CQ wake. Wakes may coalesce, so the
mutex rechecks ownership and the condition consumes only its own selected
waiter bit. One monotonic deadline spans condition waiting and mutex
reacquisition. The C waiter keeps the synchronization objects live through
both phases. The checked status describes completion of that bounded
operation and carries no kernel capability.

C read/write locks keep separate reader and writer waiter sets on those
same private queues. A final reader release can wake queued writers. The
last writer's timeout or admission rejection can wake blocked readers
while another reader still holds the lock. Both transitions publish under
the metadata guard and notify after dropping it. The waiter rechecks its
mode and participant identity after readiness.

Object storage binds its public endpoint before registration, drains requests,
then waits event-only on that same default CQ. An arrival between draining and
parking leaves an unconsumed work generation; shutdown publication wakes the
same wait. `sleep_ms_or_shutdown` similarly uses one monotonic deadline and
checks lifecycle after default-CQ wakes instead of slicing a delay into short
polling sleeps. Its caller must be the sole waiter on that queue. Unrelated
readiness neither finishes the delay nor resets its budget.

The NVMe controller waits event-only when its outstanding-command count is
zero. It keeps the checked 10 ms watchdog while commands retain DMA and reply
owners, including the final-flush/drain paths. A network receiver cannot make
the same inference: incoming packets can arrive while no transmit is pending,
so its existing missed-edge fallback remains active. Removing that fallback
requires qualification of receive notification delivery.

Periodic Raft/discovery/retransmission watchdogs and bounded hardware polling
remain explicit timed policies. Raft, DNS, discovery and reliable-message
watchdogs retain their original deadline across ordinary readiness; only an
actual clock event/watchdog expiry starts their next period. This removal does not create missing hardware
or reply notifications. Telemetry archive and other already-recorded polling
boundaries still require their own source contracts.

The sibling Sitas backend uses syscall 88 on both architectures. Its reactor and
sleep keep one monotonic budget; peer/completion wakes cannot reset it or finish
sleep early. Rejection aborts the domain because its portable executor retries
backend errors and its parker/sleep traits have no error channel. Private shard
reactors can wait event-only. Public shared parkers retain a 5 ms backstop: a
competing CQ reader can consume its shared work-generation cursor. This remains
timer recovery, not a per-waiter readiness guarantee. That notification boundary
must be qualified before removing the backstop.

CI pins every Sitas checkout to published commit
`d27f7e7b7a6e3657c9b39e53da02cf0cd8f91a78`, the checked-wait update. The prior
`94eca685` pin still emitted retired syscalls 12/42 and is incompatible with
runtime ABI 4, even if compilation and ELF signature validation succeed.
`scripts/tests/test-ci-runtime-inputs.py` checks the pinned backend against the
SDK wait number and rejects that earlier source. Developers' sibling checkout
is `../../gautelis/sitas`; changing CI's pin does not modify that working tree.

CI supplies its warning policy through `CARGO_BUILD_RUSTFLAGS`. A global
`RUSTFLAGS` replaces Cargo's target-specific flag set and would remove the
kernel's required frame pointers. Both kernel targets retain denied warnings
and frame pointers explicitly; userspace keeps its existing code generation.
This preserves panic diagnostics without widening the SITAS verifier deadline.

## Shared ring ordering and consumer ownership

The 16-byte CQ header and 32-byte records retain their ABI 3 layout. Cursor
accesses are atomic: the serialized kernel producer copies a whole record
before storing `head` with release ordering; the sole consumer acquires `head`
before copying it. The consumer releases `tail` only after that copy, and the
producer acquires `tail` before reusing a slot. Volatile payload accesses alone
do not supply this ordering. Kernel-private producer head/capacity remain
authoritative; writable userspace header mirrors never establish kernel bounds.

The SDK's `unsafe cq_read` requires a retained mapping and one consumer. It may
not race another SDK or Sitas reader on the same queue. Sitas serializes its safe
readers internally, but its lock cannot serialize an independent raw SDK reader.
The guest probe alternates the two readers sequentially after worker joins.
Neither consuming a record nor receiving readiness observes an operation result
or adopts a capability. See the [CQ ordering audit](../reports/audits/2026-10-29-cq-ring-ordering.md).
