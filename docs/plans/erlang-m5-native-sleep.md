# M5 native common millisecond sleep

Route the pinned common `erts_milli_sleep` through the participant's existing
private CQ wait, removing its POSIX `select` dependency. This is one internal
utility prerequisite; complete startup, runtime scheduling and refresh remain
separate work.

Qualified on 2026-11-28: both internal archives link, fifteen host boundary/fault
cases pass, and the complete 41-case signed campaign plus three controls passes
in one guest. All 68 final object payload hashes and the exact reachable bitmap
also verify. See the [qualification and artifact identities](../reports/milestones/2026-11-28-erts-native-sleep.md).

## Acceptance

- Require explicit `--native-sleep` after native console selection. Keep earlier
  modes and their unsupported-sleep linkage control.
- Patch only the native branch of `erl_misc_utils.c`. Verify nonnative source
  preservation against the pin, including string-literal whitespace.
- Build both actual internal archives through generated upstream Make rules.
  Link the real common function with its pinned declaration and no replacement
  ERTS symbols or unresolved strong imports.
- Preserve the upstream no-op for nonpositive durations without reading the
  clock or waiting. For positive durations, check arithmetic before waiting
  and retain one unsigned monotonic deadline across all notifications/chunks.
- Round sub-millisecond remainders upward and bound each wait to the C SDK's
  `uint32_t` range. A ready/deadline hint requires a new clock observation.
- Terminally diagnose and abort clock failure/reversal, duration overflow,
  waiter rejection, shutdown or an unexpected wait status. Do not retry a
  rejected wait or fabricate elapsed time. Failed diagnostics still terminate.
- Retain no capability, pointer, synchronization object or heap allocation in
  the helper. Use the registered participant's private CQ; leave CQ zero to its
  reactor. No kernel, syscall, SDK ownership or physical-retirement change.
- Exercise arithmetic, long chunks, early ready/deadline hints, overflow and
  error paths with an independent host clock under UBSan.
- Execute the real common function from both archives on startup and a worker,
  with deliberate unrelated wakes, a fixed deadline and exact worker join.
  Test terminal fault injection at the fixture link boundary, including failed
  diagnostics, then run the complete combined signed cohort and survivor.

Using the helper in a reactor can delay that reactor's application work. It is
a timer delay, not a substitute for resource readiness, reply observation,
cleanup confirmation or continuous ERTS clock refresh. IRQ/signal contexts,
arbitrary enclosing locks and full-runtime call sites remain unqualified.
