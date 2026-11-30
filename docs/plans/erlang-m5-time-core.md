# M5 common time initialization and finite poll deadlines

Select `--native-time-core` after `--native-early-init`. Execute the actual
common `erts_init_time` and `erts_init_time_sup` with their two high-level timer
pools, native mutex/rwmutex and initial correction mapping. Keep the upstream
default of correction enabled and multi-time-warp; do not fabricate corrected
hardware-clock capability or managed scheduler records.

The [qualification](../reports/milestones/2026-11-30-erts-time-core.md) passes
the corrected 22-fixture prototype and fresh unfiltered 202-fixture campaign,
each with three controls. All 229 stored payloads and the exact bitmap verify,
leaving 9699 free blocks on the existing explicit 64 MiB disk. Original build
and fixture failures remain separate from passing runs.

## Acceptance

- Compile whole common modules and native polling under strict warnings.
  Preserve nonnative branches and retain a real unwrapped consumer with no
  strong imports. Seven provider omissions must remove every archive copy and
  report the expected missing symbol.
- Guard metadata, common time and high-level timer constructors with startup
  identity, existing early readiness and phase-correct one-shot preparation.
  Publish readiness only after the outer timer-resolution check. Retain all
  accepted pools, locks, clock data and original charges on rejection.
- Exercise actual common monotonic, offset, timestamp and wall-elapsed reads on
  startup and a real worker. End worker/TSE/pollset borrows through exact join.
- Enable finite native poll waits only after actual common clock readiness.
  Convert the remaining ERTS interval to rounded-up milliseconds; carry one
  original absolute deadline through unrelated completed-source wakes. Verify
  expired deadlines, selected source delivery, interruption, wait rejection,
  unchanged rejection outputs and accepted-source retention/cancellation.
- Reject repeat, worker, missing-prerequisite, direct out-of-phase supervisor
  calls and monitor publication/removal. Inject unstarted first/second pool,
  mutex and correction-rwmutex rejection, distinguishing those controls from
  actual physical exhaustion or partial hardware rollback.
- Keep time-offset monitors explicitly unsupported before caller-object access.
  With no accepted subscribers, omit empty notification work rather than enqueue
  to an unstarted aux scheduler. Do not supply dummy process-signal providers.
- Run eleven new cases in a focused prototype, then all 202 fixtures and three
  controls in one fresh guest against frozen sources. Keep the existing 64 MiB
  disk, 256-slot/3072-ordinary-CQ campaign policy, 5000 ms sample age, 180-second
  boot and 60-second case deadlines. Inspect all 229 payloads and the exact bitmap.

This initializes correction data and clocks; periodic correction/UTC refresh,
scheduler timer wheels, managed driver dispatch, time-offset monitor delivery,
whole VM/BEAM boot and [orderly native lifecycle integration](../reference/erts-lifecycle.md)
remain separate gates. Success emits INFO `erts.startup.time`; independent
logging sinks remain open.
