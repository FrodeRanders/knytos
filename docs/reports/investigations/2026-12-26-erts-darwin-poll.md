# OTP receive deadlines with a Darwin QEMU main-loop timer

The original one-scheduler application timed out on unmodified QEMU 11.1.3.
The same signed service reached readiness with the optional Darwin main-loop
wait. In the two-scheduler diagnostic pair, the application took **17,200 ms**
with the change and **19,784 ms** upstream. Its budget remained **20,000 ms**.
The change is local to a separate emulator build. The installed emulator,
application timers, UTC policy and Knytos wait ABI retain their existing behavior.

## What accumulated

Four monitored workers each perform 3,000 UTC reads and a two-millisecond
receive after every read. They run concurrently, with explicit GC every 100
iterations. After the 6,500-ms idle phase, each worker has at most 13,500 ms
to finish. That allows **4.5 ms per iteration** before startup, UTC reads, GC,
scheduling outside receive and completion handling. An extra millisecond per
wait costs roughly three seconds along a worker's path. Adding the four
workers' times would overstate elapsed time.

The [guest measurements](2026-12-20-erts-wait-stages.md) separated the C
adapter's upward millisecond conversion from excess time after it entered
the kernel. The [QEMU trace](2026-12-20-erts-qemu-expiry.md) found about
529 µs of rounding at the host poll boundary and 429 µs of additional poll
time in 451 matched crossings. The [host policy test](2026-12-20-erts-host-timer-policy.md)
found less return lateness with critical absolute Mach one-shots. Those earlier
observations motivated this change. They cannot be added to predict the
duration of a particular receive in the new runs.

The [adapter](../../../ports/erts/qemu-probe/darwin-poll.h) replaces the
Darwin main loop's millisecond timeout for eligible positive waits up to
10 ms. It captures a single absolute deadline, rounds up to Mach ticks,
requests minimal coalescing and waits on the private timer queue alongside
the existing GLib descriptors. It preserves simultaneous readiness and
disposes of the timer on early I/O or interruption. The [contract](../../reference/erts-boot-probe.md#darwin-main-loop-wait)
describes errors and limits. Both the timer precision and host policy changed,
so this comparison measures their combined effect.

OTP 29.1.2 still positions relative timers on its tick grid in
`erl_hl_timer.c`. The [native event adapter](../../../ports/erts/ethr_event.c)
still rounds positive fractional milliseconds upward, and scheduling a runnable
worker takes time. The histogram covers the entire receive window. It cannot
allocate the remaining delay among those stages. Rounding down, polling or
extending the guest's budget would change the experiment.

## Native observations

The [declared matrix](../../plans/erlang-m5-darwin-poll.md) used two Cortex-A710
vCPUs, 512 MiB, a 64-MiB development disk, `erts_kernel.rs`, 5,000-ms maximum
sample age, 1,250-ms refresh interval and a 30,000-ms boot watchdog. There
was no deliberate host load or priority change. The original source has the
same deterministic BEAM hash as the [December 19 reproduction](2026-12-19-erts-continuation.md).
These are new service and kernel builds. Each row uses one signed service
image. Kernel and boot image hashes are recorded separately for each run.

The original and batched applications validate elapsed time internally.
For those runs the table shows **seconds from first publication to the
readiness log**. That interval starts before application initialization and
includes logging. It does not measure the application's precise deadline
margin. The diagnostic row uses its own reported elapsed time.

| Workload | Installed 11.2.0 | Upstream 11.1.3 | Mach 11.1.3 |
| --- | ---: | ---: | ---: |
| Original, two schedulers | 19.754 | 19.730, 19.690 | 17.071, 17.105, 17.136 |
| Original, one scheduler | — | **Timeout** | 17.427, 17.375 |
| Diagnostic, two schedulers | — | 19.784 | 17.200 |
| Batched, two schedulers | 13.063 | — | 12.905 |

The one-scheduler [failed baseline](evidence/2026-12-26-erts-darwin-poll/runs/baseline-original1-1/)
made 16 sequential UTC publications. ASID 18 logged idle completion at
17.347634 s, `{removed_failing_handler,default}` at 30.870237 s and application
startup failure with `clock_worker_timeout` at 30.879043 s. The C runtime
aborted and the kernel reported address-space abort at 30.882766 s. No worker
cleanup marker, readiness or successor admission followed. Uncorrelated
process releases cannot establish completion. The original module gives
no per-worker progress on timeout. The default logger incident remains
unresolved. Its proximity to the timeout establishes no cause.

The five original Mach runs passed on both scheduler configurations.
In the two-scheduler comparison the shortest upstream interval exceeded
the longest Mach interval by 2.55 seconds. Both unmodified two-scheduler
repeats passed this time. The earlier intermittent failures remain part
of the record. A single installed-emulator pass cannot resolve them.

Both batched campaigns passed all 12 fixtures and three negative controls.
Each had 11 clock publications. The maximum observed gap was 1.271 s on the
installed emulator and 1.266 s on the Mach build. Both stayed within the
original five-second maximum sample age.

## Two-scheduler histogram

Each column covers 12,000 measured waits, including the tails. Worker
checkpoint messages, monotonic reads, accounting and logging perturb these
two executions. Both produced all 48 checkpoints and four cleanup correlations.

| Observation | Upstream | Mach |
| --- | ---: | ---: |
| Mean receive | 4.323 ms | 3.483 ms |
| Range of worker means | 4.310–4.336 ms | 3.460–3.505 ms |
| Minimum / maximum | 2.237 / 13.629 ms | 2.108 / 11.266 ms |
| Below 2 ms | 0 | 0 |
| 2 to under 4 ms | 4,511 | 10,540 |
| 4 to under 8 ms | 7,471 | 1,451 |
| 8 to under 16 ms | 18 | 9 |
| At least 16 ms | 0 | 0 |
| Mean time outside receive per worker | 251.85 ms | 160.53 ms |
| Refresh queries during worker phase | 10 | 8 |
| Total measured active query time | 70.89 ms | 39.62 ms |
| Application time left at completion | 216 ms | 2,800 ms |

The mean receive difference is about 840 µs, or 2.52 seconds across 3,000
waits. That accounts for most of the scale of the 2.584-second difference.
Query occupancy is much smaller and can overlap worker execution. The
counts cover different active durations. These data do not isolate host
scheduling, establish a worst case or qualify general fairness.

## Verification and identity

The [host controls](../../../ports/erts/tests/darwin-poll.c) exercised real
Darwin queue registration, GLib waits, descriptor readiness, simultaneous
expiry and input, EINTR, queue disposal and descriptor reuse. They also
injected a real missing-timer error receipt, hidden successful registration
followed by EINTR and a mismatched event identity. The seven groups passed
with UBSan and in the optimized build. An initial optimized control link
omitted GLib flags and failed before execution. The corrected command and
diagnostic are retained separately in the host records.

Fourteen CLI controls rejected inconsistent binary, trace and build inputs.
Five fixture controls rejected swapped profiles, a changed module, a longer
boot watchdog and added diagnostics. Existing timer, host policy and expiry
analysis and trace lifecycle suites passed 78 controls. Each passing native
run checked the four monitor/cleanup identities, the init boot worker, LP
placement, signed replacement receipt and successful C successor. Replacement
was forced and unacknowledged in this fixture. It supplies no cooperative
shutdown evidence.

The build used macOS 27.3 arm64, Apple Clang 21, SDK 26.5, deployment target
26.0, Homebrew GLib 2.90.3 and the original source archive and wheel hashes.
Some Homebrew libraries were built for 27.0, which produced linker warnings.
The host ran 27.3. Earlier campaigns used GLib 2.90.2. The two new source
builds share configuration, Meson options and linked library lists. Only the
main-loop compilation unit was recompiled for the variant. The installed
11.2.0 result provides context and cannot establish a version effect.

| Executed artifact | SHA-256 |
| --- | --- |
| Installed QEMU | `d4879d32c434568a096720be2120ac221df818e6e714eeae7fe816f1a3aabe6d` |
| Source baseline | `4d964d076a2e8d289f750da9979d0ed213d7f4e006f289e2264ff92933424787` |
| Mach main loop | `b4c06c9684e382fbcb694df2d29faa24324c4fdefd8a730f5390e838a49fdb9b` |
| Signed original, one scheduler | `8325fe7ab81374352ce7e168fab379b3c3e4111b4510ab7140453e158b9960b6` |
| Signed original, two schedulers | `56b31e52563b69acf804e01534ceba53e6f24664b69d74d294350b0b1ecddacf` |
| Signed diagnostic | `3863fc893406735143083738b6c9e86e28c8ef90b121356cf26c9698dbe6ee07` |
| Signed batched service | `a68f08ef53a07031cc51d261cdf17dcea04fd875e44ca0c9dd4c5e883c422015` |

The [archive](evidence/2026-12-26-erts-darwin-poll/) contains the plan,
build identities, source snapshots, commands, signing and admission logs,
raw serial streams, results, verifier outputs and the failed baseline's
stopped diagnostics. Executables, complete upstream trees and development
credentials are excluded. Run `python3 -B replay.py` in the archive to verify
the ledger, match the binaries and images across the matrix and rerun the
captured analyzers. The failed run must still fail qualification. Follow the
[build and run instructions](../../../ports/erts/qemu-probe/README.md#darwin-main-loop-wait)
for a fresh campaign.
