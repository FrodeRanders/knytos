# M5 C lifecycle request view

With [host timer optimization deferred](erlang-m5-deferred-timer-latency.md),
the next functional step exposes the authenticated lifecycle reason and original
deadline to C/ERTS. The full [OTP shutdown bridge](../reference/erts-lifecycle.md)
is a separate implementation and acceptance gate.

- Add one checked synchronous copied view: reason, explicit zero reserved word
  and absolute kernel-monotonic deadline milliseconds. No capability, pointer
  into launch state or completion authority crosses this boundary.
- Validate null/alignment before observing or marking launch state. Absence
  leaves all caller bytes untouched. Read once through the existing borrowed
  runtime lifecycle view; preserve unknown reason codes and expired/maximal
  deadlines without rebasing, clamping or inventing a new budget.
- Keep the existing boolean checkpoint for event loops that need only a
  predicate. It remains a borrowed observation, not an acknowledgement.
- Test ABI layout, invalid output before observation, absence preservation,
  both known/future reasons and repeated exact deadline copies on the host.
- Exercise native C absence/null behavior in the normal clock fixture. Add an
  opt-in signed deployment-retirement fixture that blocks on CQ lifecycle
  readiness, copies the request twice, checks deployment reason/original
  deadline, completes ordinary C cleanup and permits a generation-2 successor
  only after the exact acknowledged, unforced retirement receipt.
- Retain the existing native campaign deadlines and ordinary C controls. Run
  Rust host tests, root formatting, C/native checks and evidence replay as
  applicable. Any setup/native failure stays separate from successful repeats.

This changes no kernel register contract, launch format, cleanup owner family,
worker join implementation or ERTS shutdown behavior. Positive node-shutdown,
partial-boot OTP handling, scheduler-safe stop, pending operation drain and
exact native cohort joins retain their own later gates.

Checkpoint complete: the [request-view qualification](../reports/milestones/2026-12-21-erts-lifecycle-request.md)
records 26 passing host tests, 12 native C fixtures/three controls and eight
corrupted-verifier rejections. The first native successor-cache failure remains
separate from its passing repeat. The full OTP bridge remains open.
