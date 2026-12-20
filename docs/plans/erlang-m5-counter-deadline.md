# M5 counter-deadline correction

Executed in the [counter/stage checkpoint](../reports/investigations/2026-12-20-erts-wait-stages.md).
The counter correction is qualified in scope; timer-heavy failures remain open.
The [IRQ/idle plan](erlang-m5-timer-irq.md) continues interrupt-delivery and
selection attribution.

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

## Short-event argument and duration sampling

The counter correction passes both diagnostic profiles, but observed receive
means remain around 4.3 ms. Before the next instrumented runs, fix this extension:

- An explicit service-only `--wait-diagnostics` option, used with
  `--clock-diagnostics`, recompiles the existing C event adapter with measurement
  hooks. Default builds keep their retained SDK event object.
- Sample successful ready/deadline returns for positive requested waits up to
  ten milliseconds. Capture the original nanoseconds, rounded milliseconds and
  actual C ABI call duration using two additional monotonic reads.
- Use one fixed 128-slot atomic observation ring, capped at 65,536 samples.
  Publication makes one best-effort slot claim and never waits or allocates.
  Contended/overwritten samples are counted as unavailable in each snapshot.
  These records carry timing data only and own no synchronization resource.
- The existing startup/poller reports one window after each clock publication,
  outside ERTS locks and managed progress participation. Event waiters never
  log. Deadline-returning samples have separate duration sums from ready hints.
  Windows describe short event waits across the cohort, not individual Erlang
  process identities or isolated kernel sub-stages.
- Run bounded host UBSan checks, including concurrent publication, then one
  native run per fixed scheduler profile with the original fixture and budgets.
  Preserve perturbation and sample coverage explicitly. Use disjoint windows for
  combined means. The full default regression remains the final native campaign.

## Kernel wait stages

Short-event sampling observes about 0.5 ms of rounding and another 1 ms in the
backend. Before a trace-profile run, bound its next diagnostic extension:

- Reuse the existing 16,384-slot `scheduler_trace` ring. Add short finite CQ
  entry/return, actual counter rate, watchdog preparation, park and timeout
  callback records. Correlate exact thread/generation/deadline and retain only
  complete unambiguous episodes. Existing timer-selection and dispatch records
  split timer delivery from runnable-thread delay.
- Compile all new hooks out of normal kernels. The trace-only timeout observer
  retains optional deadline data in its existing actual-layout charged allocation;
  it creates no new owner, registration, allocation or timer. Hot paths perform
  atomic trace writes and no serial output or debugger operations.
- Add an explicit development-runner option for this kernel profile. Pause and
  read the symbol-sized ring through existing private QMP/GDB endpoints only
  after ready/abort observation, before retirement or successor qualification.
  Restore the previous QEMU run state. A debugger snapshot proves no cleanup.
- Run the unchanged two-scheduler diagnostic service image and original budgets.
  Preserve perturbation, ring loss and incomplete episodes. This finite debug
  run cannot close the original intermittent failure. Finish with normal-kernel
  tests, formatting and the full default native campaign.
