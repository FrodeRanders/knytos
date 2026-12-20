# M5 counter-deadline correction

The [receive-wait measurements](../reports/investigations/2026-12-19-erts-timer-latency.md)
locate extra time in receive windows. Source inspection finds a concrete
deadline-preservation defect in `try_block_until_with_constraint`: it captures
whole milliseconds, then rebases its watchdog from a later relative remainder.
The watchdog's counter deadline can move within a millisecond; an inner wait
can also finish before the C adapter's more precise original deadline and
require another park. The contribution to measured latency requires validation.

Fix this bounded scope before the first changed-kernel run:

- Capture one saturated hardware-counter deadline at timed-wait entry, using
  the existing timer conversion. All expiration checks and watchdog preparation
  retain that exact value through storage preparation and unrelated wakes.
- Replace the internal relative watchdog-preparation interface with an explicit
  absolute-deadline interface. Reuse its existing admitted node, cancellation
  handle, sponsor, generation, callbacks and explicit cleanup. Keep source
  registration, post-guard notification, IRQ policy and cancellation order.
- Keep zero-timeout readiness checks and distinct admission failures. Leave
  scheduler sleep's separate relative minimum-duration contract unchanged.
  Public timeout units, syscall registers and runtime ABI remain unchanged.
- Exercise past and far-future deadline preservation through real owning-node
  preparation/disposal and its original private sponsor. Run the existing kernel
  tests before and after the change (release, two LPs, no network, 120 seconds),
  host lifecycle tests, and workspace formatting checks.
- Reuse the unchanged diagnostic ELFs for one- and two-scheduler focused runs.
  Reuse the original timer-per-read two-scheduler ELF for three focused repeats,
  keeping the 6,500-ms idle phase, 20,000-ms workload deadline and 30,000-ms boot
  watchdog. Preserve every failure separately. Run the full default batched
  campaign on the final kernel sources.

Compare identical service images and policy across kernels. Passing finite
timing repeats cannot establish a latency bound or close logger failure,
startup-rollback, general pressure or orderly native-shutdown findings. If the
measured delay persists, retain the correction's separate correctness result
and continue with timed-event/CQ stage measurements rather than changing budgets.
