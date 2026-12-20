# ERTS M5: Darwin one-shot timer policy

In a declared host comparison, requesting `NOTE_CRITICAL` substantially reduces
observed timer return lateness. Default absolute one-shot timers average
**286–887 µs late** across 0.5–2-ms intervals; otherwise identical critical
timers average **42–59 µs late**. This measures a policy flag's effect in this
execution profile. It does not expose a kernel wake instant, remove long tails
or qualify a QEMU replacement backend.

The original native deadline failures remain open. No QEMU or guest timing
policy changed. The preceding diagnostics were committed and pushed as
`a416017b`; this is a separate follow-up to the
[host wait checkpoint](2026-12-20-erts-host-poll.md).

## Declared profile and ownership

The [plan](../../plans/erlang-m5-host-timer-policy.md) fixed 400 rounds at each
of 0.5/1/1.5/2 ms with rotating backend and duration order. All **4,800 samples**
are present: 1,600 default timers, 1,600 critical timers and 1,600 contextual
GLib waits. No sample or tail event was excluded.

Both timer paths use `EVFILT_TIMER`, `EV_ONESHOT`,
`NOTE_MACHTIME | NOTE_ABSOLUTE` and the same deadline calculation; only
`NOTE_CRITICAL` differs. Darwin documents this flag as requesting stricter
timer-coalescing behavior. It remains a request, not a hard latency guarantee.
[Darwin event documentation](https://keith.github.io/xcode-man-pages/kqueue.2.html)
describes the timer flags; the matching SDK definitions are archived.

One hosted context retains the pipe, queue, exact epoch/deadline and armed state.
Readability, interruption and expiry remain distinct. EINTR retries receive from
the existing armed timer without resubmitting its deadline. Early readiness
requires an exact delete receipt before reuse. An explicit `ENOENT` delete
receipt establishes absence within the exclusively owned queue, including
uncertain interrupted submission. Unknown states stop with the context retained
through process exit. The queue is closed before its pipe descriptors.
This is a hosted diagnostic owner, not a new Knytos capability or cleanup family.

Mach absolute ticks bracket each call; outer monotonic and thread-CPU clocks
bracket those samples. Fixed storage is allocated before timing and printing
follows all samples. The timebase is **125/3 ns per tick**. All selected intervals
convert exactly to ticks; general conversion rounds upward. GLib retains its
original upward millisecond conversion, adding 500 µs at 0.5/1.5-ms requests.
Kernel event return timestamps include userspace event checking after the
syscall and do not identify timer firing or thread wake time.

The thread's requested QoS is captured as **33 (`QOS_CLASS_USER_INTERACTIVE`)**,
relative priority zero, unchanged at the end. No affinity, QoS, priority or host
power settings were changed. The getter does not reveal QoS overrides; effective
kernel scheduling state was not captured. The optimized executable uses Clang,
SDK 26.5, deployment target 26.0, Homebrew GLib 2.90.2, macOS 27.3/Darwin 27.3.0
and XNU `13432.61.2~6`. The complete timed subprocess is bounded to 30 seconds.

## Results

Each cell is mean return time beyond the originally requested interval, with
400 observations per backend/duration. Paired differences join only the same
round and duration; the calls occur sequentially and are not simultaneous
counterfactual executions.

| Interval | Default timer | Critical timer | GLib comparator | Median default minus critical |
| --- | ---: | ---: | ---: | ---: |
| 0.5 ms | 285.5 µs | 42.0 µs | 994.2 µs | 251.0 µs |
| 1 ms | 512.6 µs | 49.1 µs | 493.8 µs | 499.7 µs |
| 1.5 ms | 717.0 µs | 46.8 µs | 1,415.7 µs | 748.0 µs |
| 2 ms | 886.5 µs | 59.3 µs | 934.6 µs | 994.0 µs |

Critical-timer p95 lateness is 54.7/52.0/64.5/143.8 µs at the four intervals.
Their maxima are **2,297.7/1,575.2/1,610.6/1,692.3 µs**. Every duration has
negative paired differences as well: some critical calls were slower than
their default partner. All these events remain in the archive and statistics.
The largest contextual GLib lateness is 5,581.5 µs. No worst-case bound or
universal per-call improvement follows from these results.

Outer CPU means are 15.6–18.9 µs for default timers, 12.4–16.8 µs for critical
timers and 17.6–20.1 µs for GLib. Signed wall-minus-CPU estimates are retained;
enclosing CPU includes sampling work and supplies no exact decomposition of
kernel waiting versus wake-to-run scheduling. Monotonic resolution reports
1,000 ns and CPU-clock resolution reports 42 ns. Tick units and converted
statistics do not establish physical accuracy or an error bound.

GLib's timing distribution differs from the preceding host campaign. Its input
sequence and interleaved work also differ, and that earlier run did not capture
QoS. These separate executions cannot attribute the difference to QoS, load or
any other specific cause. Within this campaign the two timer paths retain the
same implementation, owner, captured QoS and deadline calculation while varying
the requested flag.

## Validation and evidence

Ten real controls pass under UBSan and again in the optimized executable:
default/critical expiry identity, early readable notification with confirmed
delete/reuse, interrupted submission retained through cancellation, repeated
EINTR under one absolute deadline, error receipts distinct from expiry, and GLib
readiness. Timer epochs 9–3,208 occur exactly once in the timed cohort after the
eight control epochs. Every timer event has the exact identity, epoch and one
expiration; all GLib calls return timeout without readiness/error.

Returned event flags are `0x35`, with returned `fflags` zero. Requested policy
flags are established by the identified producer and its exact recorded syscall
inputs; returned zero `fflags` are not treated as a policy echo or substituted
with inferred values.

Thirty analyzer controls pass before the timed campaign, rejecting changed
policy/deadline/epoch, missing or duplicated records, stale events, wrong
order/duration, readiness/errors, invalid clocks and boolean integer fields.
The existing host runner gains explicit `--timer-policy` selection. Its default
profile is also rebuilt and rerun: all 4,800 observations and 17 real controls
pass with the original host-poll source. Both raw campaigns remain separate.
Python syntax, existing host analysis controls, evidence replay and prior
artifact ledgers pass.

No Rust source or guest launcher changed. The preceding normal native campaign
remains the latest native qualification; an unchanged guest was not rebuilt for
these standalone host tests.

| Artifact | SHA-256 |
| --- | --- |
| Timer-policy probe source | `d28c3f40e308e6c22b76007dcca4d991e11339db0d904d52439ab351c74fcaef` |
| UBSan control executable | `c2bf24bf33dfbe80ec8e4adce6850f55bc3464182445ef66b7ce6e53356c2d32` |
| Optimized timer-policy executable | `9e319a679d778b778f03fc4e14f0f5a970299508f5bede0bec33b6faddbe2e39` |
| Raw timer-policy observations | `9908d96100057bb559be78c7327701c5402f3ad541fd932e533377157148bfe7` |

The [archive](evidence/2026-12-20-erts-host-timer-policy/) contains both exact
run manifests/raw records, controls, analysis, build/symbol records, SDK contract
excerpts, declared plan, source snapshots and replay with a SHA-256 ledger.
System libraries and executed binaries are identified by hash rather than stored
in Git. Historical failures and passing repeats remain separate.

This qualifies a useful host timer-policy knob for further experiments. A
QEMU integration still needs a bounded owner for descriptor interests, timer
epoch/deadline and cancellation, correct handling of readiness/EINTR/error and
the complete original native workload budgets. The current result supplies
neither that implementation nor native deadline acceptance.
