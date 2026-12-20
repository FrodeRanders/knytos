# M5 QEMU timer/GIC correlation

The [IRQ/idle checkpoint](../reports/investigations/2026-12-20-erts-timer-irq.md)
locates roughly 0.8 ms before acknowledged timer service in qualified idle
intervals. Declare this next bounded experiment before its first native run:

- Reuse the unchanged two-scheduler diagnostic service ELF, traced kernel,
  resource policy and 6,500/20,000/30,000-ms idle/application/boot budgets.
  Add no guest hooks, owners, polling or scheduling/timer policy changes.
- Add an explicit development-runner option requiring the existing focused
  kernel trace profile. Enable a fixed timer/GIC event set through QMP just
  before service admission; disable it after ready/abort observation and before
  the existing stopped kernel-ring capture. Retain the actual QEMU binary and
  event-catalog identities and CPU-index/host-thread mapping.
- Route host trace output to a separate file with timestamp prefixes. Check a
  32-MiB observation threshold on the runner's existing bounded wait loop and
  fail the campaign on overflow. This is a monitored threshold, not a hard
  filesystem quota; retain the observed size and any overshoot. Preserve partial
  enable/disable failures and always close the QMP connection and guest process.
- Correlate exact CPU/comparator values, redistributor virtual-timer PPI 27
  rising edges and matching IAR1 reads. Timer events without CPU identity must
  use the captured vCPU thread map or remain unassigned. Exclude ambiguous,
  repeated, changed, incomplete and unsupported register/offset episodes.
- Treat host log timestamps and guest counter ticks as separate clock domains.
  Any proposed constant-offset alignment must satisfy common causal brackets:
  guest park precedes the matched comparator-write log; that write precedes the
  matching guest comparator-armed record; host IAR logging precedes the guest
  IRQ-branch record. Reject empty/inconsistent brackets or reversed per-thread
  timestamps. Do not equate timer ticks, QEMU expiry ticks and host wall time.
- Run host controls for event lifecycle, threshold failure, CPU mapping,
  parser/correlation ambiguity and clock constraints. Then run one focused
  diagnostic campaign, retaining failure as failure. Synchronous host logging
  perturbs execution; compare with the separately retained unlogged captures,
  without claiming that their individual events or timing are interchangeable.
- Finish with the full default native campaign and Python/diff checks. Kernel
  sources are unchanged, retaining the preceding 17-group qualification. Keep
  historical failures and remaining host/emulator/exception-entry uncertainty
  explicit in a separate report and immutable evidence.

QEMU's [tracing documentation](https://www.qemu.org/docs/master/devel/tracing.html)
describes the log backend, timestamp prefix and event controls. Installed
`trace-events-all` supplies the exact event grammar. Tagged
[ARM helper source](https://raw.githubusercontent.com/qemu/qemu/v11.1.3/target/arm/helper.c)
informs causal ordering; it is not proof that the installed bottle reproduces
that source build. Reject an unsupported installed event set before admission.

## Shared host-thread discovery

The initial capture rejected duplicate vCPU host-thread IDs before enabling any
event or admitting the service. Retain that setup failure. QMP supplies a shared
thread ID on this installed profile, so thread identity cannot assign its generic
timer events to one CPU. Allow the shared mapping as captured data, preserving
all CPU indexes. Read the accelerator's thread property when available.

Before a subsequent workload capture, use only globally unique comparator-write
values with a matching same-CPU guest park/armed/IRQ episode to establish a generic
event's CPU. Repeated values remain ambiguous. CPU-specific GIC raises/IAR reads
can still be measured within the host clock without this generic-event assignment.
Do not silently substitute host thread identity for CPU identity.

## Installed log grammar

The next capture reveals UTC ISO-8601 microsecond prefixes with no host-thread
field, unlike the tracing manual's example. Before interpreting its data,
qualify this exact grammar and reject reversed file-order timestamps. Generic
timer events remain CPU-unassigned unless the global comparator value and guest
episode uniquely establish their origin. No host-thread identity is synthesized.
