# Native ERTS common time core

`--native-time-core` requires `--native-early-init`. The real common
`erts_init_time(1, ERTS_MULTI_TIME_WARP_MODE)` runs after the integrated early
constructor graph. It initializes the actual time supervisor, two high-level
timer preallocation pools, time mutex, correction rwmutex and initial correction
data. The outer common timer-resolution check precedes readiness publication.
`erts_knytos_init_time_core` selects this reviewed profile; direct out-of-order
supervisor and high-level timer-pool initialization reject.

The earlier native pre-init prepares the actual common system-time metadata.
That boundary now has its own one-shot startup fence. Failure there uses the
existing ethread fatal provider, available before common allocator initialization.
Later core preparation uses the common bounded fatal reporter.

| Owner/phase | Meaning |
| --- | --- |
| System metadata 0 / 1 / 2 | Unstarted / preparation entered / published |
| Time core 0 / 1 / 2 | Unstarted / actual common initialization entered / resolution checked and ready |
| Supervisor 0 / 1 / 2 | Unstarted / timer pools and locks may have entered / initial mapping complete |
| High-level timer pools 0 / 1 / 2 / 3 | Unstarted / first entered / first complete, second entered / both complete |

Startup identity precedes startup-owned reads. Readiness uses release/acquire
publication; detailed snapshots remain startup-only. Every accepted pool and
lock stays in the existing runtime-lifetime graph. Failed preparation retains
all earlier backing and charges; it does not run finalizers, destroy a partial
graph or authorize initialization replay. Test injections before pool/lock
providers do not qualify physical allocation failure or rollback.

The native clock still truthfully reports an uncorrected OS counter. The common
supervisor initializes its real correction coefficients and offset from the
native counter/authorized UTC pair. Actual common monotonic, time-offset,
timestamp and elapsed-wall reads run on startup and native workers.
Initial coefficients are zero; no scheduler correction timer or periodic UTC
refresh producer is installed by this step. Those remain necessary for a
long-running VM and are separate from successful initial clock reads.

Time-offset monitor publication/removal reject with `ENOTSUP` before touching
a caller monitor. No subscriber is accepted. Offset-change notification has
no work for that empty observer set; it must not enqueue a fictitious message
to an unstarted aux scheduler. An inconsistent nonempty graph rejects. The
nonnative implementation remains preserved. Actual monitor delivery requires
the later monitor/process-signal integration; no dummy providers supply it.

With the core ready, the startup-owned native pollset accepts finite absolute
ERTS deadlines and still rejects managed progress data. Each wait computes the
remaining interval from `erts_get_monotonic_time(NULL)`, rounds that interval
up to milliseconds and retains the original deadline through unrelated source
wakes. A backend timeout is rechecked against the same ERTS deadline. The
reviewed compile-time unit is nanoseconds, enforced by a static assertion.
No raw OS-counter epoch is substituted for an ERTS timestamp.

Before readiness, finite waits return `ENOTSUP` without changing caller output.
Expired deadlines still observe already available source results through a
nonblocking backend wait. Deadline expiry and interruption return zero result
length; neither cancels accepted sources. Wait-admission rejection returns
`ENOMEM` while preserving caller output and the complete pollset/source owners.
Deletion and explicit source close retain their existing separate semantics.
No finite deadline establishes cancellation or physical retirement.

The [M5 acceptance step](../plans/erlang-m5-time-core.md) covers real worker clock
reads, exact joins, finite deadlines across unselected completions, interruption,
rejection and explicit cancellation. Managed participants, active scheduler timer
wheels, correction/refresh production, driver dispatch, VM/BEAM boot and the
[native orderly shutdown bridge](erts-lifecycle.md) remain open.
