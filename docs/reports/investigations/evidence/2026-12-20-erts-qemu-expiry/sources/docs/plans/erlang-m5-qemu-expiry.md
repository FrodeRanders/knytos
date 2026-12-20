# M5 QEMU poll and timer-expiry observations

The [host timer/GIC checkpoint](../reports/investigations/2026-12-20-erts-qemu-timer.md)
places most matched excess before GIC raise tracing. Inspection of the installed
binary finds nanosecond poll timeouts rounded upward to milliseconds before
`g_poll`. Declare the next causal boundary before timed runs:

- Preserve the installed emulator and all existing captures. Obtain QEMU 11.1.3
  source in a temporary build tree, recording archive/source, compiler, dependency,
  configuration and executable identities. Do not install or replace host tools.
- Build an unmodified source baseline, then a diagnostic variant with bounded
  observations only. A source build is a separate execution profile from the
  installed bottle; compare it explicitly before transferring conclusions.
- Record the actual main-loop poll timeout, its existing millisecond conversion,
  poll result and before/after virtual and monotonic clocks. Keep existing poll
  calls, readiness handling and timeout calculations unchanged.
- At virtual-timer callback entry, sample explicit CPU identity, comparator,
  offset/period and QEMU virtual/monotonic clocks before recalculation. Use a
  same-thread main-loop epoch to establish poll/callback context; unknown or
  overflowing context stays unqualified. Never infer CPU from a nearby line.
- Use fixed-size transient diagnostic storage and defer formatting until after
  the measured timer batch where practical. Bound output using the existing
  monitored threshold. No new guest owner, allocation, timer, polling, IRQ or
  scheduling policy is introduced. Measurement still perturbs execution.
- Qualify only complete matching epochs and timer identities. Separate positive
  timeout returns from readiness/error returns. Attribute deadline-to-callback
  time to rounding, difference between requested and remaining time, actual poll
  overrun, and post-poll dispatch using the same virtual clock. These observed
  components are not counterfactual performance guarantees or OS scheduling proof.
- Before native captures, exercise positive/zero/infinite conversions, context
  identity, missing/overflowed episodes, timestamp ordering, readiness/error
  exclusions and phase arithmetic. Preserve the existing failure outcomes.
- Run one source-baseline and one diagnostic two-scheduler campaign using the
  unchanged service ELF/policy and 6,500/20,000/30,000-ms idle/application/boot
  budgets. Rebuild the same kernel source profile and record each image identity.
  End with the normal installed-emulator campaign and relevant Python/C checks.

Source/build failures are setup failures, not native workload results. If the
source profile cannot be built or sufficiently qualified, retain the installed
disassembly finding and state the remaining dynamic-attribution limit. Do not
replace nanosecond waits with zero-timeout polling or relax budgets for a pass.

Checkpoint complete: the [source-build results](../reports/investigations/2026-12-20-erts-qemu-expiry.md)
retain two original-deadline failures and a passing normal repeat. Direct
CPU/comparator matches place most observed callback lateness at the poll
boundary; attribution within that span remains open. No timing policy changed.
