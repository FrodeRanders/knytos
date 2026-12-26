# Native ERTS lifecycle integration

Knytos requests cooperative shutdown through authenticated launch lifecycle
state and wakes the domain's default CQ. The request supplies a reason and an
absolute deadline in the kernel's monotonic millisecond epoch; see
[`ShutdownRequest`](../../crates/knytos-rt/src/lib.rs) and
[scoped retirement](scoped-deployment-launch.md#retirement-owner).
No Unix signal delivery or signal-handler execution is required.

The pinned OTP Unix adapter uses signals as an input transport. Its default
[`erl_signal_handler`](https://github.com/erlang/otp/blob/d199a49a01a2079afb6f2c5c9ae047cd4555e68d/lib/kernel/src/erl_signal_handler.erl) handles SIGTERM by calling `init:stop()`; SIGHUP falls
through its generic handler. SIGQUIT and SIGUSR1 select different halt/crash
behaviors. The native port must preserve the requested lifecycle meaning,
without representing a Knytos shutdown as a fictitious Unix signal.

The **join probes** below exercise cooperative retirement for idle and busy
driverless fixtures during replacement and node shutdown. General service shutdown remains open. The complete
contract is as follows.

1. The native reactor observes and retains the original authenticated request,
   reason and deadline. Close ordinary work admission and request the orderly
   OTP stop sequence once through a scheduler-safe VM control message. Do not
   call Erlang code synchronously from a syscall, IRQ, native worker or retained
   backend lock. During partial boot, use a phase-correct native terminal path;
   an unstarted OTP `init` process cannot receive the stop request.
2. Run application/supervision shutdown while the required schedulers and native
   completion producers can still make progress. An immediate `erlang:halt()`
   or domain abort does not substitute for application shutdown.
3. Settle or explicitly cancel accepted native operations, drain output and
   keep their buffers, exact roots, authority and original charges until the
   corresponding confirmed terminal result. Stop VM/native workers in dependency
   order and end their borrows through exact joins. A worker-return message or
   timeout is not a retirement receipt.
4. Startup invokes `knytos_shutdown_complete()` only after VM shutdown,
   external-resource disposal, reactor closure and exact joins. The existing C
   boundary runs finalizers/local heap cleanup and acknowledges the pending
   request. The node coordinator retains its separate service/device and
   physical-reclamation obligations.
5. Every shutdown phase consumes the original remaining budget. Do not restart
   the deadline after a wake, application stop or drain phase. Expiry is failure
   to finish cooperatively; the existing supervisor's forced-retirement policy
   remains authoritative. Never acknowledge completed cleanup to hide expiry or
   uncertain resource completion.

The C ABI exposes boolean `knytos_shutdown_requested()`, distinct shutdown wake
status and a checked `knytos_shutdown_request(&view)` copy, plus terminal
`knytos_shutdown_complete()`. The copied view has reason, an explicit zero
reserved word and the original absolute kernel-monotonic deadline milliseconds.
`KNYTOS_UNAVAILABLE` leaves all output bytes untouched; null/misaligned output
returns `KNYTOS_INVALID` before observing/marking launch state. Other ordinary C
pointer-validity requirements remain the caller's responsibility. Unknown reason
codes remain explicit, and an expired deadline is copied without rebasing.

This synchronous view borrows the existing authenticated Rust lifecycle state;
it transfers neither a launch capability nor completion/release authority.
Repeated observation marks the request seen and recopies the current published
view. A subsequent authenticated node-shutdown transition can change the reason
and shorten the enclosing deadline. Retain the earliest admitted deadline and
never extend/restart the operation budget from a later observation. This C
adapter adds no atomic-snapshot guarantee beyond the existing runtime view;
concurrent publication/partial-boot handling remains part of bridge qualification.
The ERTS bridge must retain that exact request with its native stop/drain state
and consume the original remaining budget. The copied C fields cannot be used
to reconstruct an owner or authorize acknowledgement. A checked request view
and clock initialization do not qualify orderly OTP shutdown. See the
[C request-view scope](../plans/erlang-m5-lifecycle-request.md).

## Waiting while shutdown is pending

An ordinary blocking CQ-zero wait reports the published request on every
attempt. Continuing that loop unchanged can starve the producers needed for
shutdown. After recording the request, startup can instead use the worker
profile's [pollset drain wait](../../ports/libc/README.md#owning-native-pollset-prerequisite).
This keeps the same CQ lease, interrupt flag and Rust-owned timers. Pass the
earliest observed absolute lifecycle deadline across every phase, including
any earlier observation outside the pollset. The pollset retains tighter limits
for its own lifetime. A change of reason alone does not interrupt a drain.
Recheck the request at phase boundaries and before deciding on completion.

A local timeout can leave time for another operation. Drain expiry ends
cooperative waiting. Neither result settles a source or authorizes cleanup.
The millisecond wait can return late, and publication can race a readiness
observation. Check the enclosing deadline again after processing a result.
The supervisor remains responsible for enforced retirement.

This primitive covers the C reactor's timer and interrupt sources only.
The default ERTS adapter still uses ordinary waits. The experimental stop profiles
switch to drain waits.

## Application stop probe

The isolated `--stop-probe` service build assigns delivery to CQ zero before
worker creation. Private synchronization stays available. Startup records the
original request and earliest observed deadline, stops starting UTC refreshes
and queues one immediate atom via the system message dispatcher to the exact
first PID. The dispatcher takes responsibility for delivery after the poller
has resumed managed participation. A log of dispatch alone proves no delivery.

In its running loop, init consumes its saved observer and boot reference once.
The matching observer calls `init:stop()` on an Erlang scheduler. Application
master deaths are then expected. The native request remains with startup.
Like OTP's ordinary stop message, the control atom is visible to Erlang code
in this domain. It carries no authentication or cleanup authority. The probe
assumes a trusted fixture. A request handled in the boot loop aborts without
acknowledgement. Other boot races remain unqualified.

The probe initializes the real empty OTP port table so `erlang:ports/0` can
enumerate it during shutdown. No Unix drivers are installed. After upstream
`clear_system` and `stop_heart`, init reports its PID and parks instead of
halting. The table, reactor and native workers remain with the domain.
An expired drain wait parks startup on its private queue pending forced
retirement. Failure paths retain the existing terminal policy. No path in the
probe calls `knytos_shutdown_complete()`. The two-second deployment grace
bounds this fixture only. UTC freshness during longer drains, pending service
calls and ordinary work admission during shutdown remain open.

## Replacement during application startup

The two-scheduler `--partial-boot-probe` selects the exact
`partial_stop_service` fixture. It holds the application inside `start/2`
after init is registered and the boot worker exists. The original boot
watchdog remains armed. The host requests signed replacement on the callback
entry record, without waiting for normal service readiness.

When the control message reaches the boot loop, init reports its own PID and
the live boot worker identity, then invokes the terminal abort path. The
runner requires the original init PID, distinct observer, callback and boot
worker PIDs, exactly one request dispatch and a matching kernel abort. It
rejects a boot timeout, normal boot completion, service readiness, application
stop, worker join or ordinary C exit record. The exact predecessor receipt
must report `acknowledged=false forced=false` before the successor launches.
The domain ended itself. No cooperative cleanup or forced retirement is
credited. The [fixture results](../reports/milestones/2026-12-22-erts-partial-stop.md)
cover this boot phase only. Requests before init publication, races at
boot completion and the historical startup rollback fault remain open.

## Cooperative retirement of the idle fixture

`--join-probe` selects the preceding application stop sequence with a different
terminal transition. The builder compares the complete captured application
against a deterministic compilation of `stop_service` and the checked-in
resource. The profile admits two normal schedulers, one dirty CPU scheduler,
one dirty I/O scheduler, one auxiliary worker, a system message dispatcher
and the startup poller. There are no async pool workers, external ports or
application native operations to settle. This inventory is essential.

* The original init process reaches its zero-status halt after OTP cleanup.
  Only that PID, after native dispatch, can publish stop intent through the
  patched halt BIF. The upstream suspend/yield releases the running process.
  No joining or backend notification occurs while the BIF holds its lock.
* Workers check stop intent after preparing their normal sleep interest.
  They enter a terminal wait with the run queue unlocked and the temporary
  thread-event borrow returned. Managed schedulers and the auxiliary worker
  leave progress in its prepared-wait state. Dirty workers are unmanaged.
  The first arrival interrupts CQ zero. Startup resets the interrupt before
  checking arrivals and pokes the existing sleep records to wake peers.
* Once all five producers have arrived, startup requests dispatcher closure.
  The dispatcher finishes its local batch, drains queued messages and checks
  closure under its queue mutex. It releases that mutex before reporting idle.
  All six workers retain their stacks and thread-local events until startup
  releases them together. No participant resumes VM work afterward.
* Arrival bits only identify waiters to wake. Startup closes thread creation
  and joins the original generation-bound Rust owners via the ethread roster.
  Failure retains the failed handle and rejects acknowledgement. The supervisor
  remains the outer bound for blocking joins. Startup then clears its local
  events, closes the pollset, flushes output and checks the remaining budget.
  C termination requires an empty roster, runs finalizers and frees the tracked
  heap. A last request and monotonic deadline check precedes acknowledgement.
  The check and kernel observation are separate events. Require the exact
  supervisor receipt before accepting a successful replacement.

OTP metadata still contains pointers into the stopped VM. This path is
terminal and cannot restart the VM or run ordinary VM callbacks after release.
It relies on whole-domain C allocation cleanup. The probe does not establish
safe teardown with arbitrary NIFs, drivers, outstanding loans, new work or
destructors that need a live scheduler. See the [native join results](../reports/milestones/2026-12-22-erts-native-join.md).

## Cooperative retirement under load

`--busy-join-probe` uses the same fixed worker roster and compares the entire
captured package against the checked-in `busy_stop_service` fixture and its
deterministic compilation. Each supervised child runs on a separate normal
scheduler. It queues one numbered batch at a time and announces its PID after
16 batches. The supervisor starts the second child after the first announces
readiness. Both must be active before service readiness.

During `prep_stop` the application sends one reference-tagged drain request
to each original child. When a child receives it, the child stops admitting
batches, completes the one already queued, then reports its PID, lane,
counts and checksum. The application waits for both matching replies.
The supervisor then shuts down the children in reverse startup order. The
existing deployment deadline bounds the entire sequence, including joins.

Before starting the cohort, startup submits a 60-second buffer-free timer
through the owning pollset. The timer has no registered ERTS interest. Only
startup uses its scalar source selector. After exact joins and before pollset
closure, startup checks that no result was cached, closes that exact source
and verifies the selector is stale and the original interval has not elapsed.
The Rust completion owner performs cancellation, terminal wait and close.
The timer supplies pending work, never a shutdown deadline or a readiness
signal for worker retirement.

The [busy fixture results](../reports/milestones/2026-12-22-erts-busy-stop.md)
cover finite CPU and message load with one local timer.

## Replacement with an accepted native call

The [RPC fixture](../reports/milestones/2026-12-23-erts-rpc-stop.md)
selects the exact idle application with `--rpc-stop-probe`. The host
deploys a separate signed `m4.hold` publisher and grants the OTP deployment
call access. Startup reserves C worker slot 7 outside the six ERTS records.
That worker copies two bytes into an owned payload and submits one named
call through the Rust service adapter. The server takes the moved memory
and retains the reply token. Replacement requires both application readiness
and server acceptance. The adapter's original one-second call budget remains
in force. Timeout, rejection and ordinary completion fail this test.

On authenticated stop, startup publishes cancellation before signalling
the worker's private queue. The interruptible wait observes the predicate
on the same queue as the pending call. The Rust adapter retains the
connection through observation and settles the pending owner before the
completion callback. Startup requires cancellation status and an exact
worker join after the six ERTS joins and before pollset closure. Only then
can C cleanup and acknowledged retirement complete.

The [late reply variant](../reports/milestones/2026-12-23-erts-late-reply.md)
uses `--erts-late-reply` to grant the signed C successor call access to
the same server. After predecessor retirement, the successor binds one
connection. Opcode 2 asks the server to consume the held token once.
Only a failed reply attempt returns 42. A fresh opcode 6 call on the same
connection must return deployment sequence 1. Startup joins the worker
before reporting success. Verification separates the generations at the
supervisor receipt because the successor can reuse the predecessor ASID.

The rejection establishes that the held reply fails after retirement.
It does not identify the first instant the token became unusable or the
specific IPC error. The server drops the moved memory after handling the
original message. Borrowed buffers and Erlang-facing RPC admission remain open.

## Forced retirement during application shutdown

The two-scheduler `--stalled-stop-probe` accepts only the standalone
`stalled_stop_service` package. The service reaches readiness with a live
supervisor. On signed replacement the original init observer requests
shutdown. The application verifies its supervisor is alive, records entry
into `prep_stop/1` and waits indefinitely. No application timer ends this
wait. The signed deployment grace remains 2000 ms.

The runner requires a single dispatch and callback entry. It rejects a
completed application stop, init drain, native shutdown stages, C exit,
domain abort or acknowledgement. The supervisor must report forced
retirement of the captured generation and principal before the successor
launches. Only the successor may claim clean C exit after that receipt.
The [two runs](../reports/milestones/2026-12-23-erts-stalled-stop.md)
exercise fallback with an unresponsive callback. A forced receipt alone
cannot distinguish explicit force from deadline expiry. Exact timing,
completion races and cleanup of outstanding calls remain separate gates.

## Signed node shutdown

Run one ready idle or busy join fixture with `--erts-node-shutdown` and
`--erts-boot-probe-only`. The host submits one signed shutdown intent
with live management clients. This path omits the replacement image.
The agent announces its enclosing deadline. The fixture must receive
reason 2 with a positive deadline at or before that limit, drain through
the original init and observer, join all six workers, close the pollset
and finish C cleanup before the supervisor acknowledges node shutdown.
The busy fixture also drains both lanes and cancels its pending timer.

The node retirement receipt must match the launch ASID and principal,
carry the same nonzero root generation as the acknowledgement, and precede
the agent's transition to connector shutdown. Management ingress must
drain its clients, the agent must retire cooperatively, and PSCI power-off
must lead to a guest shutdown event and a successful emulator exit.
The [captured runs](../reports/milestones/2026-12-23-erts-node-stop.md)
cover one OTP deployment per guest.

For idle and busy fixtures, add `--erts-short-node-phase` to sign a 1000 ms
phase budget instead of 5000 ms. The deployment grace remains 2000 ms and
the overall node budget remains 60000 ms. At initial retirement the kernel
takes the earlier of the agent's absolute deadline and the local deployment
deadline. The shorter phase therefore requires the [exact agent deadline](../reports/milestones/2026-12-23-erts-node-deadline.md)
at OTP dispatch. Replay checks the signing records and rejects even a
one-millisecond difference. This exercises initial deadline selection.
An already pending replacement receiving a new node deadline is a separate
case.

The same node command accepts the exact `--stalled-stop-probe` image
as a [forced retirement control](../reports/milestones/2026-12-23-erts-node-stalled.md).
It requires reason 2 and the same deadline containment. After entry into
`prep_stop/1` the application remains blocked. Its receipt must identify
the launch ASID and principal, a nonzero root generation and
`acknowledged=false forced=true` before connector shutdown. An application
acknowledgement, worker join, C exit or domain abort fails the control.
The deployment agent must still retire cooperatively and the guest must
power off. The agent's acknowledgement applies only to its own shutdown.

### Node shutdown during replacement

The [overlap fixture](../reports/milestones/2026-12-23-erts-overlap-stop.md)
uses a 10000 ms deployment grace by default. The runner option
`--erts-retain-deadline` sets a 4000 ms deployment grace. Both variants
use a 5000 ms node phase budget.
The exact `stop_service` variant holds `prep_stop/1` for two seconds.
After admission of generation 2, the host waits for callback entry before
submitting node shutdown. The agent must announce its deadline
before the callback resumes. The interval creates an opportunity for
overlap. The observed ordering establishes whether overlap occurred.

Startup retains the original reason 1 request and takes the minimum
deadline on subsequent observations. It records the first reason 2 update
before the worker join record. The [paired tests](../reports/milestones/2026-12-23-erts-retain-deadline.md)
check both the deadline copied from the lifecycle request and the deadline
retained by startup. Each must equal the minimum of the initial replacement
deadline and the agent deadline. The second request cannot extend the
original budget. Comparing both values prevents the local minimum from
concealing an extension in the incoming request. The original init and
observer receive one stop.
Generation 1 must retire with an acknowledged, unforced node receipt and
the admitted successor must never launch before power-off.

This test checks observation by a later startup checkpoint. It does not
establish immediate wakeup on a changed reason, atomic request snapshots
or behavior at simultaneous expiry. Forced
termination of the agent remains outside this qualification.

### Node shutdown with an accepted call

The [two-service fixture](../reports/milestones/2026-12-23-erts-rpc-node.md)
pairs `--rpc-node-probe` with `--erts-node-shutdown`. It uses the same
moved payload and named hold service as the replacement fixture. The host
completes both TLS health checks before launching the client. The original
45-second management budget includes this preparation. The 1000 ms call
budget is unchanged. The host requires client readiness and server
acceptance before submitting shutdown once with four held ingress peers.

The client and server can observe shutdown in either order. The worker
must report exactly one outcome. Local cancellation requires the published
predicate and interrupted wait status. Dropping the server's held token
can instead produce a successful observation of the scalar IPC cancellation
result (`-3`). This interpretation is specific to the hold protocol, whose
opcode 1 never sends a scalar reply. Ordinary responses, timeout and wait
rejection fail the fixture. The worker must settle before its exact join
and pollset closure. Both domains require separate acknowledged, unforced
receipts before the agent starts draining connectors.

The separate `--rpc-client-node-probe` selects hold opcode 7. After observing
shutdown, the server retains the original reply token through one 250 ms
timer, without receiving further requests. This is a deliberate bounded
fixture stall, not a cancellation-readiness wait. It neither restarts the
signed deadline nor establishes completion. The client must observe local
interruption after publishing its cancellation predicate; peer cancellation,
timeout and successful replies reject this variant. After the pause the
server consumes the token with one late reply attempt, which must fail after
the client's terminal cancellation record and before server retirement.
The timer and token use the existing Rust owners. Exact client joins and
both acknowledged retirement receipts remain required. This fixture adds
no reply-token cancellation notification or production drain protocol.
The [captured runs](../reports/milestones/2026-12-26-erts-client-node.md)
observe local cancellation and client retirement before the retained late
reply attempt and server retirement.

This covers a single held call between two deployments. It leaves concurrent
successful replies, multiple calls, borrowed buffers and forced peer shutdown
open.

## Acceptance

Acceptance requires signed deployment retirement and whole-node shutdown under
idle and busy VM workloads, application stop callbacks, a request during boot,
unrelated wakes, pending native calls, repeated observation, deadline expiry
and forced retirement. Require exact worker joins, original-deadline evidence
and the correct acknowledgement ordering. AtomVM's existing native shutdown
qualification supplies a precedent, not proof for official ERTS.

The [packaged service profile](erts-boot-probe.md#packaged-persistent-service)
now stays running after boot. Its qualification deliberately uses zero-grace
signed replacement and requires the existing kernel forced-retirement receipt
before a C successor. That idle-service control observes no cooperative
acknowledgement and closes none of the orderly-shutdown acceptance items above.
