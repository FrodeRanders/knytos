# ERTS receive-wait and refresh-query measurements — 2026-12-19

Bounded diagnostics concentrate the observed delay inside managed receive-wait
windows. Native waits requested for two milliseconds averaged 4.35–4.53 ms;
stock OTP references averaged about 3.00 ms. Active-phase refresh queries
occupied 68–90 ms in aggregate. Query occupancy alone does not directly explain
the several seconds of additional receive-wait time; scheduling or wakeup
amplification remains possible. Attribution within the native timed-wait path
remains open.

## Fixed workload and outcomes

The [declared plan](../../plans/erlang-m5-timer-latency.md) retained four workers,
3,000 UTC reads and two-millisecond receive waits per worker, GC every 100
iterations, a 6,500-ms idle phase, one **20,000-ms** application deadline and
the independent **30,000-ms** boot watchdog. Measurements add two monotonic
reads and integer accounting per wait, plus checkpoint messages and parent
logging every 250 iterations. These instrumented runs preserve their own
identities separately from the [unchanged-image reproductions](2026-12-19-erts-continuation.md).

| Profile | Outcome | Application elapsed | Last reported waits per worker | Mean receive wait across workers | Active query occupancy |
| --- | --- | ---: | ---: | ---: | ---: |
| Stock OTP, one scheduler | Ready | 15,512 ms | 3,000 | 3.000–3.001 ms | Not measured |
| Stock OTP, two schedulers | Ready | 15,515 ms | 3,000 | 3.001–3.003 ms | Not measured |
| Native, one scheduler | Ready | 19,841 ms | 3,000 | 4.353–4.378 ms | 67.986 ms |
| Native, two schedulers | **Failed: `timer_probe_timeout`** | 20,002 ms | 2,750 | 4.514–4.526 ms | 89.876 ms |

The successful native capture correlates four distinct managed worker exits
with native process-local cleanup, followed by init's exact normal boot-worker
completion. Signed replacement remains forced and unacknowledged, with a
successful C successor. Native participant joins and orderly VM shutdown remain
unqualified.

The failed capture retains all four latest checkpoint summaries, reports no
worker cleanup correlation or readiness, and ends with the exact ASID's domain
abort. Its 2,750 counts are lower bounds at the latest checkpoints, not exact
iteration counts at timeout. Failure reporting again removes the default
logger handler. Neither that finding nor the earlier startup-rollback incident
is closed by these measurements.

## Timing interpretation and instrumentation

For the complete single-scheduler native workload, each worker spent
13.059–13.133 seconds inside measured receive windows, versus roughly nine
seconds on stock OTP. Time outside those windows was 0.164–0.234 seconds per
native worker; it includes UTC reads, GC, scheduling and instrumentation.
It is not a CPU-time measurement. Receive windows include timer preparation,
waiting and resumption, so they do not isolate kernel timer delivery.

Ten query records were published in each active phase. Their maximum individual
durations were 10.720 and 13.551 ms respectively. Publication-based phase
classification and parent log delivery do not establish precise overlap with
individual worker waits. These finite observations on the fixed QEMU profile
establish no worst-case or physical-hardware latency guarantee.

Service-only `--clock-diagnostics` appends `query_ns` to existing publication
records using the policy's existing monotonic observations. The duration is
retained with the prepared sample across publication backoff. No new query,
clock read, resource owner, thread or admission allowance is introduced. Failed
queries without an ending observation are not measured; a reversed measurement
clock fences the diagnostic adapter. Default builds preserve the existing log
grammar and policy.

The next diagnostic boundary is the native timed event/CQ handoff, including
[nanosecond-to-millisecond conversion](../../../ports/erts/ethr_event.c),
[event deadlines](../../../crates/knytos-cabi/src/sync/event.rs), CQ admission
and scheduler resumption. Conversion is an inspected boundary, not a confirmed
cause. Runtime timing policy and the original workload budget remain unchanged.

## Validation and retained evidence

- Twenty-two default/diagnostic clock-policy cases pass under host UBSan,
  including duration retention, unchanged clock-read counts and reversed-clock
  terminal fencing.
- Stock references pass with six corrupted-capture controls rejected per profile.
  Native verifiers reject ten corruptions for the successful capture and nine
  for the timeout capture. Three CLI/identity controls reject invalid analysis.
- Timeout analysis requires explicit `--allow-timeout` and retains
  `outcome: timeout` and `campaign_outcome: failed`; ordinary analysis rejects
  the failed campaign. It never grants readiness or cleanup success.
- The final default two-scheduler batched regression passes **12 fixtures and
  three controls**, plus twelve corrupted clock-verifier captures. It observes
  eleven publications across 13.072026 seconds. Its unsigned ELF is byte-for-byte
  identical to the restored baseline from the preceding checkpoint.

The [evidence directory](evidence/2026-12-19-erts-timer-latency/) retains raw serial
captures, stock reference outputs, verifier results, negative-control diagnostics,
the pre-run plan and relevant source snapshots, and a SHA-256 ledger.
[Validation metadata](evidence/2026-12-19-erts-timer-latency/validation.json)
identifies each unsigned ELF, source inputs, build/run commands, kernel/firmware,
QEMU configuration and separate campaign outcomes. Full generated build manifests
and executables are not archived; their hashes and relevant metadata are retained.

OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, picolibc to
`2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`. Native campaigns use QEMU 11.1.3,
two Cortex-A710 vCPUs, 512 MiB RAM, a 64-MiB development disk and
`erts_kernel.rs`, with the original five-second sample age and 1,250-ms refresh
interval. No Rust, runtime ABI or resource-policy source changed. M5 remains open.
