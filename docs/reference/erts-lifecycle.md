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

The official ERTS shutdown bridge remains **unimplemented**. Its contract is:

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
