# M5 owning native timer-source pollset

Select `--native-pollset` after `--native-safe-hash`. This supplies an actual
owning native reactor prerequisite with buffer-free kernel timers as its first
source. It does not implement common `erts_poll_*`, driver descriptor readiness,
socket operations or `erts_init_check_io`. The early ERTS prefix still ends
after errno initialization.

Qualified on 2026-11-29: the unfiltered campaign passes 135 signed fixtures
and three controls, nine provider omissions, strict common/fixture compilation,
18 C ABI and 77 runtime host tests, and four serial-observation tests. All 162
payloads and the exact bitmap verify on the explicit 48 MiB disk, leaving
32458 free blocks. See the
[qualification](../reports/milestones/2026-11-29-erts-pollset.md) for artifact
identities, original failures, fixed repeats and scope limits.

## Contract

- `knytos_rt::owned::TimerSet` retains eight actual `Completion` owners in fixed
  storage. Reserve a slot and a domain-local nonzero token before submission;
  publish only after timer acceptance. Tokens never repeat across sets, failed
  submissions or cancelled sources, and exhaustion rejects before submission.
  A token is an observation ID, not a capability or proof of completion.
- The native C pollset retains this set and a CQ-zero reactor lease together.
  Startup alone creates, submits, observes, cancels and destroys. Registered
  peers may set its atomic interrupt flag and post a hint; retain the complete
  object through their exact joins before exclusive destruction. Reset occurs
  on startup before source recheck and wait.
- Every timer's real kernel producer posts to CQ zero. While the object lives,
  overlapping C event waits reject busy. Callers must also exclude independent
  ring readers and submissions that require their own CQ records. Callers must
  keep the launch CQ and its mapping unchanged through the borrow. This lease
  is not a general runtime-wide CQ ownership API.
- Drain a bounded ring prefix, then observe actual terminal state through the
  retained completion. Neither a stale ring record nor an unrelated wake can
  identify a successor token or fabricate a result. Terminal observation is
  one-shot; consuming the source permits slot reuse with a fresh token.
- Hold one monotonic deadline across all wakes. Observe the real owner after
  the final expiry sample. Waiter admission rejection, timeout, lifecycle and
  manual interruption remain distinct; none removes or resubmits accepted work.
  Outputs change only on success, and an operation error has a result record
  with its token and unavailable status.
- Cancellation removes only the exact live token and drops its actual local
  timer owner outside guards. Timer cancellation terminates that buffer-free
  producer before close. Explicit destruction cancels remaining sources, ends
  the CQ lease and frees typed storage. C finalizers may close the pollset;
  a still-live owner fences normal C heap disposal and aborts with the owner
  retained. Do not generalize this policy to IPC loans or remote socket close.

## Qualification gates

- Strict C11/`-Wextra`/`-Werror` compilation of the actual fixture, unwrapped
  references to all six pollset functions and expected C ABI omission rejection.
  Removing the C ABI also removes `_start`: independently retain the real C
  entry so section collection cannot silently discard the control's imports.
- Guest execution of real timers, zero/finite waits, bounded unrelated-wake
  pressure, cross-worker interruption and exact joins, worker mutation rejection,
  eight-source saturation, stale token rejection across cancellation/set reuse,
  pending-timer destruction and CQ lease release.
- An unclosed owner with an accepted timer runs its C finalizer, then rejects
  normal C exit before plain heap disposal and emits exact-domain abort evidence.
- Host checks cover acceptance failure, pending/nonterminal rejection retention,
  one-shot terminal errors, cancellation/drop ordering and token exhaustion.
  Shared production wait policy is checked for decreasing budgets, early wakes,
  expiry-racing completion and distinct admission/interruption/deadline results.
- Rebuild the full unfiltered signed cohort, preserving the reviewed 256-slot
  profile, explicitly selected 48 MiB disk, five-second clock policy and existing deadlines.
  Inspect every persisted payload and the exact allocation bitmap.

The preceding 32 MiB image has 1746 free 512-byte blocks (893952 bytes). The
two new signed ELF fixtures alone occupy 763280 bytes in the development build,
before metadata and changes to the full bundle. Select 48 MiB before the full
campaign to retain headroom; keep the deployed/default 16 MiB selection and v4
extent-allocation rules unchanged. This is finite fixture capacity planning,
not acceptance of false extent exhaustion or a deadline extension.

Kernel timer admission rejection, heap/mapping exhaustion and an active wait
admission failure are not guest fault-injected by the timer fixture. Host
substitution tests and source contracts do not claim physical-release proof,
fairness, arbitrary callbacks or whole-domain retirement.

Next integrate real source-specific accepted operations and their buffer borrows
before exposing native descriptor tokens through common poll/check-I/O. Keep
poll interests distinct from the complete operation: deleting an interest must
not cancel an uncertain loan or provide replay authority. Managed progress and
the existing poll-thread interrupt association need separate integration.
