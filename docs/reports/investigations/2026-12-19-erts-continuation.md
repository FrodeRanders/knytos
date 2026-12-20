# ERTS M5 continuation and intermittent timer deadline — 2026-12-19

The active development thread is the official Erlang/OTP port, **M5** of the
[programme](../../plans/erlang-runtime-port.md). The previous branch was merged
into `main` at `59b23dc9d572e01f92fada68443af379ffc07f67`; the working tree was
clean when this investigation began. Its last change qualified periodic UTC
refresh, exact init completion and managed dictionary GC. M5 remains open.

## Restored baseline

The previous generated platform/service exports under `/private/tmp` were
absent. A fresh export was rebuilt through the complete native math-BIF stage,
using the [manual's explicit configure selections](../../manual-v2/chapters/23-erlang-applications.tex).
OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d` and picolibc to
`2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`. Configure and its component controls
completed successfully. No runtime, ABI, resource-policy or fixture source was
changed.

The current batched clock workload passed the full two-normal-scheduler native
campaign: **12 fixtures and three controls**. Its clock verifier rejected all
12 corrupted-capture controls and correlated four worker cleanups and init's
exact boot-worker completion. It observed 11 clock publications across
13.040282 seconds, with a maximum publication gap of 1.263238 seconds. These
finite measurements establish no worst-case latency guarantee. Signed service
replacement remained forced and unacknowledged, followed by its successful C
successor; orderly native shutdown remains unqualified.

Ten clock-policy cases passed under host UBSan, with source identities matching
the previous qualification. Stock OTP 29 / ERTS 17.0.3 passed both current and
preserved original workloads with one and two normal schedulers. The original
stock references took 15.752 and 15.716 seconds; the current references took
12.773 and 12.847 seconds, measured around the complete host invocation.

## Timer failure remains intermittent

The preserved original fixture performs 3,000 two-millisecond receive waits per
worker, with four workers, a 6,500-ms idle phase and one original **20,000-ms**
application deadline. It was rebuilt against the current native adapters and
executed three times using the same unsigned service image. The independent
boot watchdog remained 30,000 ms; limits were retained across all attempts.

| Native capture | Outcome | Clock publications | First publication to readiness |
| --- | --- | ---: | ---: |
| `original-run` | Passed, including four cleanup correlations and init completion | 17 | 19.945518 s |
| `original-repeat-1` | `clock_worker_timeout`, domain abort before readiness | 16 | No readiness |
| `original-repeat-2` | `clock_worker_timeout`, domain abort before readiness | 16 | No readiness |

Both failures also emitted `{removed_failing_handler,default}` during failure
reporting. Maximum observed publication gaps were 1.268890 and 1.270592 seconds.
Continued clock publication does not locate the timer delay: captures lack
per-worker progress and individual refresh-query durations. The publication
span also starts before the application's own deadline, so it cannot measure
the exact remaining budget of the passing attempt.

This reproduces intermittent failure of the original workload on current
adapters. The [December 6 failed artifact and captures](../milestones/2026-12-06-erts-clock-refresh.md)
remain separate; that artifact was not re-executed. The batched workload's
success does not close the timer or failure-reporting findings. The earlier
startup-rollback signal-queue incident also remains unresolved.

## Continuation scope

The next bounded diagnostic batch should record per-worker timer progress and
latency distributions alongside individual refresh-query duration, on both fixed
scheduler profiles. Declare its workload, overhead and deadlines before running;
retain partial progress on failure and exact monitor/cleanup correlations on
success. Use those observations to distinguish scheduler/wakeup delay from
refresh-query occupancy before changing runtime behavior.

Full `erl_start` integration, broader failure/GC/pressure coverage and orderly
native shutdown remain the main M5 gates. Hardware-derived initial sizing is
optional follow-up; connection transfer remains deferred.

## Retained evidence

The [evidence directory](evidence/2026-12-19-erts-continuation/) contains unchanged
raw serial captures for the passing campaign and all three original-fixture
attempts, host outputs, the configure command, and a SHA-256 ledger.
[Compact validation metadata](evidence/2026-12-19-erts-continuation/validation.json)
retains source/ELF identities, build and run commands, boot policy, kernel and
firmware identities, QEMU arguments, campaign verdicts, verifier controls and
the measurements above. Full generated build manifests and executables are not
archived here; their hashes and relevant metadata are retained.

Native campaigns used QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, a 64-MiB
development disk and `erts_kernel.rs`, retaining the five-second clock sample
age and 1,250-ms refresh interval. This checkpoint establishes a reproducible
continuation baseline and an open diagnostic target, without claiming M5 closure.
