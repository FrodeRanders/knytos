# M5 timer interrupt and selection attribution

Executed in the [IRQ/idle checkpoint](../reports/investigations/2026-12-20-erts-timer-irq.md).
The measured excess predominantly precedes the acknowledged timer branch in
qualified idle intervals. Host/emulator versus exception-entry attribution and
the original intermittent workload failure remain open.

The [wait-stage checkpoint](../reports/investigations/2026-12-20-erts-wait-stages.md)
observes 0.787 ms mean target-to-selection lateness in a failed trace-profile
run. Selection can run from the timer IRQ or idle reconciliation. Fix the
following scope before another native trace run:

- Reuse the existing bounded `scheduler_trace` ring and unchanged service ELF.
  Add AArch64 timer-branch begin/end records after GIC acknowledgement and
  before EOI. Read the actual virtual comparator/control and interrupted ELR
  without altering registers, IRQ policy, dispatch, timer queues or owners.
  This is Rust dispatcher timing, not the first vector instruction or hardware
  interrupt assertion time.
- Add selection-scan begin/end records around the existing captured cutoff and
  due-prefix selection. Match exact LP/cutoff and the already qualified
  thread/generation/deadline episode. Distinguish complete timer-IRQ intervals,
  observed non-IRQ scans, truncated context and ambiguous coverage. Never
  attribute a selection to a merely nearby interrupt.
- All new hooks compile out of ordinary kernels; hot paths only write fixed
  atomic records. No extra owner, allocation, registration, timer, serial
  logging, spinning or deadline adjustment. Keep the 16,384-slot bound and
  post-verdict debugger capture.
- Extend the analyzer behind an explicit option, retaining old capture support.
  Check IRQ/scan correlation, missing and cross-LP context, comparator ordering
  and phase arithmetic with synthetic controls before native execution.
- Run the unchanged two-scheduler diagnostic service once with the original
  6,500-ms idle, 20,000-ms application and 30,000-ms boot budgets. Preserve its
  outcome separately. If attribution moves before the acknowledged IRQ branch,
  do not infer host emulation versus guest masking without further evidence.
- Finish with the normal kernel suite and default full native campaign, workspace
  formatting and Python syntax checks. Record significant results and immutable
  evidence separately from earlier checkpoints; keep intermittent failures open.

The bounded diagnostic goal is to select the next causal boundary. This phase
does not authorize a timer-unit change, a scheduling-policy change or relaxed
workload acceptance criteria.

## Idle interval qualification

The first IRQ-context run passes at 19,944 ms. Of 497 qualified timer-IRQ
episodes, 494 interrupted the instruction immediately after idle `WFI`. Mean
target-to-acknowledged-branch time is 0.808 ms, versus 0.006 ms from branch to
selection. Before a second trace run:

- Add one trace-only idle marker immediately before the existing unmask/`WFI`
  block, capturing actual comparator/control and DAIF without changing them.
  Identify the post-WFI instruction through the captured kernel's disassembly.
- Trace begin/end of other acknowledged IRQ branches as well. Qualify an idle
  interval only when the latest same-LP idle marker predates the exact deadline,
  the comparator matches at idle and timer IRQ, it was enabled/unmasked, the
  interrupted PC is the verified post-WFI instruction, and no intervening
  acknowledged IRQ or unmatched context can conceal handler work.
- Preserve the fixed ring, capture timing, resource model and unchanged service
  ELF/deadlines. Keep all excluded samples and source counts explicit. Timing
  begins before trace publication and the unmask/WFI instructions, not at a
  hardware sleep acknowledgement. This cannot separate host scheduling, emulator
  comparator/injection behavior, or unobserved exception entry instructions.
- Run synthetic exclusion/arithmetic controls before that one native repeat.
  Retain both runs separately, then perform the original final regression checks.
