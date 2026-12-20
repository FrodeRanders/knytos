# M5 timer latency diagnostic batch

**Status:** Executed within the fixed scope below. The
[measurements](../reports/investigations/2026-12-19-erts-timer-latency.md)
concentrate delay in receive windows; native timed-wait/CQ attribution and the
failed two-scheduler campaign remain open.

Continue the [intermittent deadline investigation](../reports/investigations/2026-12-19-erts-continuation.md)
without changing timeout, admission or cleanup policy.

Before the first diagnostic native run, fix this scope:

- Four monitored workers, bound as in the original fixture, each perform 3,000
  UTC reads and two-millisecond receive waits, with GC every 100 iterations.
- Retain the 6,500-ms idle phase, one 20,000-ms application deadline and the
  independent 30,000-ms boot watchdog. Exercise one and two normal schedulers.
- Each worker measures its observed receive-wait duration in microseconds and
  reports cumulative count, elapsed time, sum, minimum, maximum and six histogram
  buckets every 250 iterations. Thresholds are 2, 4, 8, 16 and 32 milliseconds.
  The parent emits at most 48 progress records, four worker identities and four
  successful cleanup records, or four retained progress summaries at timeout.
- Measurement adds two monotonic reads and integer accounting per wait. Parent
  logging and messages also perturb execution; these runs characterize the
  instrumented workload and cannot replace unchanged-image reproductions.
- The explicit service-only `--clock-diagnostics` build option appends query
  duration to each existing clock-publication record. It uses the two existing
  monotonic observations surrounding query execution, adds no query or read,
  and retains the measured duration with the exact prepared sample across
  publication backoff. Failed queries without an ending observation are not
  measured. Default builds retain their existing record format.

First run stock OTP references and both host clock-policy variants under UBSan.
Run one focused native diagnostic campaign per scheduler profile. Preserve a
timeout as a failed campaign with partial measurements; diagnostic analysis must
not convert it into service readiness or cleanup success. Validate sequential
progress, histogram accounting, worker identities, exact cleanup on success,
query measurements and rejection of corrupted captures. Then run the ordinary
batched-workload regression on final default sources, including the full native
campaign. Broader repeats require a new observation or source change.

Compare observed worker wait/other time with query occupancy before selecting a
runtime change. Findings must distinguish measurement from causal attribution.
Keep the earlier timer failure, logger-handler removal and startup-rollback
incident open until their own acceptance criteria are met.
