# M5 Darwin main-loop timer experiment

Resume the [deferred timer work](erlang-m5-deferred-timer-latency.md).
The prior source trace measured both upward millisecond rounding and excess
time in the host wait. Test whether a single absolute Mach one-shot requesting
`NOTE_CRITICAL` can carry the short positive QEMU main-loop deadline while
GLib continues to observe all original descriptor interests. Keep the installed
emulator intact. Build a separate uninstrumented QEMU 11.1.3 baseline and a
patched binary from the same tree, configuration and linked dependencies.

Limit the experiment to positive main-loop waits through 10 ms. Pass zero,
infinite and longer waits through QEMU unchanged. Preserve one upward-rounded
Mach deadline from entry, report original descriptor results including races
with expiry, and propagate errors and EINTR. Dispose of the exact timer before
return. No polling loop, shorter periodic wake, scheduler tuning or change to
the guest timebase, wait ABI, sample age, budgets or application source.
Check actual Darwin expiry, cancellation, simultaneous events, interruption,
error and descriptor handling before running the modified VM.

## Declared native matrix

Run serially with two Cortex-A710 vCPUs, 512 MiB, 64-MiB development disk,
`erts_kernel.rs`, the current pinned platform, 5,000/1,250-ms UTC age/refresh
and 6,500/20,000/30,000-ms idle/application/boot budgets. No concurrent builds,
host priority changes or synthetic host load during measurement. Guest pressure
is four workers with 3,000 two-millisecond waits and periodic GC each, on two
normal schedulers and a single shared scheduler. Keep the original archived
[Erlang fixture](evidence/erts-clock-refresh/sources/ports/erts/tests/clock_refresh_service.erl)
separate from the diagnostic and current batched applications.

| Workload | Installed 11.2.0 | Source baseline | Mach variant |
| --- | ---: | ---: | ---: |
| Original, two schedulers | 1 | 2 | 3 |
| Original, one scheduler | 0 | 1 | 2 |
| Timer histogram, two schedulers | 0 | 1 | 1 |
| Normal batched refresh, two schedulers, full C campaign | 1 | 0 | 1 |

Use the same application image within each row. Keep every failure, including
launch or verification failures, separate from repeats. Require all modified
cases to pass the unchanged deadlines, worker/boot-worker correlation,
publication, placement, retirement and successor checks. Compare elapsed
observations and histogram means without discarding tails. A pass applies
only to this finite profile. Host contention, hardware latency, general
fairness, UTC accuracy, logger removal and cooperative shutdown have separate
acceptance criteria.
