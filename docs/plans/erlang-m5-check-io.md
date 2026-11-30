# M5 common check-I/O initialization and native poll API

Select `--native-check-io` after `--native-pollset`. The generated configure
header selects `ERTS_KNYTOS_CHECK_IO` explicitly. The native sys header uses
64-bit non-contiguous observation tokens and rejects foreign descriptor
backends. Generated emulator Make selects actual common `erl_check_io.o` and
native `erts_poll_native.o`; the older standalone wake holder is retained only
in its separately qualified fixture archive.

The actual common initializer now has a restricted native implementation of
the eight `erl_poll_api.h` functions to call. This stage executes
`erts_init_check_io` after the real allocator/errno prefix. The [time-core step](erlang-m5-time-core.md) adds finite ERTS deadlines after
actual clock initialization. Full managed driver dispatch and complete emulator
startup remain open.

## Ownership and execution contract

- Startup initializes once using private canonical arguments for one pollset,
  one poll thread and disabled scheduler polling. Validate role, allocator
  publication, argument vector and phase before common parsing mutates anything.
  Retain phase-one prefixes through any terminal preparation failure.
- Execute actual upstream argument parsing and common allocation: pollset vector,
  real pollset, poll-thread vector and 512 result slots. Prepare 128 driver-event
  locks, the mutex-backed preallocation spinlock and the real 1024-slot hash
  with its 16 locks. This is 145 mutex constructions. Counts configure one
  common poll-thread record, not a spawned managed ERTS thread.
- Retain the native wrapper, Rust-owned C ABI pollset and every pending or
  terminal source in the same graph. The first sources remain real buffer-free
  kernel timers. Limit total source metadata to eight slots, including cached
  results. Admit a free metadata slot before submitting; failure preserves
  every previous source and output.
- Native ADD/MOD arm input interest and DEL removes interest only. It never
  cancels or drops an accepted operation. Observe actual terminal state through
  Rust owners and retain unselected results. Delivery disarms interest once;
  explicit rearming can observe the same stable terminal data without replaying
  timer submission. Opaque tokens never become array indexes or capabilities.
- Closing an individual source requires DEL first. Pending local timers cancel
  through their actual owners; cached terminal bytes require no kernel cleanup.
  Stale tokens cannot select or cancel successors. Querying selected events via
  a Unix FD array returns `ERTS_POLL_EV_NONE` (unknown), never fabricated zeros.
- The supported poller is startup, with no managed progress participant.
  Peers borrow the actual common poll-thread record for interruption through
  exact joins. Reject unsupported caller mutation. The C ABI retains CQ-zero
  exclusivity, including its original lifecycle/rejected-wait policy.
- Support `ERTS_POLL_NO_TIMEOUT` and `ERTS_POLL_INF_TIMEOUT`. Finite deadlines
  require the actual common time core; otherwise reject with `ENOTSUP` before
  outputs or sources change. Once initialized, carry the original absolute
  ERTS deadline through wakes and recheck backend timeout on that same axis.
  Never alias it to raw OS counter timestamps. Rejected CQ
  wait admission returns `ENOMEM`, outside upstream's immediate `EAGAIN` retry
  path. Readiness, timeout, interrupt and lifecycle retain distinct outcomes.
- Explicit terminal stop follows peer quiescence, cancels the Rust backend,
  ends its CQ lease and fences reuse. Retain the closed outer wrapper because
  common poll-thread records still borrow it. Common vectors, tables and lock
  backing remain runtime-owned until ordinary C exit. Do not destroy active
  locks or free a wrapper still referenced by common records.
- Common `erts_check_io` dispatch rejects before managed-progress or driver
  state access. No fake scheduler, port, NIF resource or managed participant
  closes that gate. Native initialization does not qualify those callbacks.

## Acceptance

- Compile whole common source and native/fixture code under strict warnings;
  preserve nonnative common source/header behavior. Keep C23 adaptations native:
  mutable diagnostic scratch, a correctly typed hash-debug callback and scoped
  unused declarations. Do not hide incompatible function-pointer warnings.
- Retain unwrapped references to actual common init, thread association and
  interruption, and every poll API function. Provider omissions reject without
  relying on `_start` to retain the consumer. Permit no unresolved strong import.
- Exercise actual init and record association, one-shot input, rearming without
  resubmission, retained unselected results, DEL without cancellation, stale
  identities, capacity rejection, finite-deadline rejection with unchanged
  outputs, cross-worker interruption/exact joins and terminal stop.
- Cover repeated/worker initialization, fourth driver-mutex constructor failure,
  C ABI backend constructor rejection, malformed private arguments and rejected
  managed dispatch with an accepted timer. Retain the complete prefix, original
  C block count and diagnostic witness; no finalizers or failing-stack cleanup.
- Run the full unfiltered cohort on the existing explicit 48 MiB disk and
  reviewed 256-slot campaign profile. Keep clock and observation deadlines.
  Verify all payloads, allocation disjointness and the exact reachable bitmap.

Native poll memory info includes typed C wrapper and Rust backend bytes; it
excludes allocator overhead and kernel records. The normal common dispatcher,
finite clock mapping, managed poller ownership and source-specific IPC/socket
buffers are the next integration boundaries. Structured `erts.io` diagnostics
reuse console capture; separate log sinks remain independent work.
