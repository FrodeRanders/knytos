# M5 hosted poll-boundary qualification

The [source QEMU checkpoint](../reports/investigations/2026-12-20-erts-qemu-expiry.md)
places most sampled comparator lateness at the poll boundary. Disassembly of
the linked Homebrew GLib shows that its `g_poll` calls Darwin `select`. Declare
the next experiment before collecting timings:

- Preserve every prior campaign and the installed emulator. Add a standalone
  hosted C diagnostic, with no guest or QEMU timing-policy change.
- Identify the GLib executable/library, OS/kernel, compiler, SDK and probe source.
  Link against the same Homebrew GLib used by the source QEMU profile.
- Measure `g_poll`, direct `select` and direct `poll` with one retained pipe read
  descriptor and the same positive 1-ms or 2-ms timeout. Rotate backend order
  across a fixed 600 rounds, giving 600 observations per backend/duration.
  Direct `select` uses the Darwin extension symbol found in GLib disassembly.
  Do not treat different system interfaces as interchangeable implementations.
- Allocate fixed sample storage before measurement. Retain the pipe until all
  calls finish. No per-sample printing, allocation, retry, repeated zero-timeout
  polling, CPU affinity, priority or host power-setting changes. Bound the whole
  subprocess to 30 seconds; incomplete runs fail rather than supply shortened
  timing cohorts.
- Record outer thread CPU time, bracketed around inner monotonic/raw-monotonic
  wall samples. Include a clock-only control with the same sample sequence and
  a volatile fixed integer loop as a CPU-accounting sanity control. Read clock
  resolutions without interpreting advertised units as physical accuracy.
  Outer thread CPU can include probe work outside the inner wall interval.
  Wall-minus-CPU is therefore a diagnostic lower estimate of time off CPU, with
  sampling/accounting uncertainty; it does not locate a kernel wake instant.
- Exercise actual retained-descriptor readiness, negative ignored descriptors,
  error propagation and signal interruption before the timing campaign. Test
  repeated EINTR handling separately with one absolute deadline, never silently
  reclassify an interrupted call as a timeout or restart its budget. The timing
  campaign itself performs one call per observation and excludes no failures.
- Require complete sample counts, supported grammar, matching input identities,
  ordered clocks, timeout return status and exact arithmetic before reporting.
  Preserve signed values and negative observations; do not subtract a control
  mean to invent a corrected latency. Corrupted/missing samples must reject.
- End with repeatable analysis of archived raw records, relevant hosted tests
  and existing evidence-ledger verification. No Rust or guest behavior changes;
  retain the preceding normal native campaign rather than rebuild an unchanged
  guest solely for this standalone host diagnostic.

These are separate host executions, not a reconstruction of any failed QEMU
event. A similar excess outside QEMU narrows the necessary machinery without
proving its exact contribution to the VM. Timer coalescing, actual blocking and
wake-to-run scheduling remain combined without a qualified kernel scheduling
trace. This phase does not qualify a higher-resolution QEMU wait backend.

Checkpoint complete: the [host results](../reports/investigations/2026-12-20-erts-host-poll.md)
reproduce excess through GLib and direct system interfaces without QEMU. The
waiting thread's CPU span is small relative to wall time. Kernel waiting,
timer policy and wake-to-run latency remain combined; native failures stay open.
