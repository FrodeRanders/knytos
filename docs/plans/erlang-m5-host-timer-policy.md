# M5 Darwin timer-policy comparison

The [host wait checkpoint](../reports/investigations/2026-12-20-erts-host-poll.md)
reproduces timeout excess outside QEMU. Declare a separate controlled policy
comparison before timing:

- Keep QEMU, guest sources, all previous captures and their original outcomes.
  Change only the policy flags of one-shot timers in a standalone host process.
- Compare default and `NOTE_CRITICAL` Darwin `EVFILT_TIMER` timers using the same
  `NOTE_MACHTIME | NOTE_ABSOLUTE` deadline and `EV_ONESHOT` lifecycle. Add GLib
  `g_poll` as a contextual comparator, preserving its original upward millisecond
  conversion. These interfaces have different notification semantics.
- Use 400 rounds at each of 0.5/1/1.5/2 ms with rotating backend/duration order:
  4,800 complete observations. Retain every tail or failure. Allocate fixed
  storage and prepare one owning pipe/kqueue context before timing. Bound the
  whole subprocess to 30 seconds; do not spin, alter budgets or change host
  affinity, priority, QoS or power settings.
- Sample thread CPU and monotonic clocks around Mach absolute begin/end ticks.
  Use the captured timebase to round requested intervals upward to whole ticks.
  Kernel timers use that exact captured absolute deadline. Observe the actual
  thread QoS class and reported clock resolutions. Units and converted lattice
  do not prove physical precision or an error bound.
- Retain the pipe, queue, exact timer epoch/deadline and armed state together.
  Read readiness, interruption and timeout are distinct. After EINTR, wait on
  the same armed timer without resubmitting its deadline. Early readiness or
  cancellation requires an exact delete receipt before reuse; unknown/error
  states stop the campaign with the context retained through process exit.
- Exercise actual expiry, early readable-descriptor notification, exact deletion
  and reuse, error receipts, single EINTR and repeated EINTR under one absolute
  deadline before timing. Join signal producers before releasing their context.
  A single nonblocking drain is allowed only as a bounded stale-event control.
- Validate exact record counts/order, timer epoch and deadline, supported policy
  flags, return/event identity, clock order and arithmetic. Missing samples,
  readiness/errors in the expiry cohort or changed deadlines reject the whole
  analysis. Add synthetic corruptions before collecting the timed campaign.
- Archive original/final sources, identities, raw records, controls and replay.
  Run relevant hosted checks and verify existing ledgers. No guest behavior
  changes: retain the latest normal native qualification without an unchanged
  guest rebuild.

The flag comparison can measure its effect on observed return latency in this
execution profile. It does not expose a kernel wake instant, isolate scheduling
from timer delivery, reconstruct a prior QEMU event or qualify a replacement
QEMU backend. Any native timing-policy change still needs a separate declared
profile, full notification/error semantics and unchanged service deadlines.

Checkpoint complete: the [policy results](../reports/investigations/2026-12-20-erts-host-timer-policy.md)
show lower observed return lateness when requesting `NOTE_CRITICAL`, while
retaining millisecond tails and negative paired differences. No QEMU policy
changed and the native failures remain open.
