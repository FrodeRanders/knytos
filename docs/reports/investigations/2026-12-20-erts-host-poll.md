# ERTS M5: hosted wait-boundary measurements

A standalone host probe reproduces substantial timeout excess outside QEMU.
For 600 observations at each duration, the linked GLib's `g_poll` exceeds a
1-ms budget by **270 µs on average**, and a 2-ms budget by **527 µs**. Direct
Darwin `select` has similar typical excess. The waiting thread accumulates only
about 15–23 µs of CPU time per wait across the three tested backends. Much of
the measured excess therefore survives a conservative subtraction of thread
CPU time. Actual blocking, timer policy and wake-to-run scheduling remain
combined; no kernel wake instant was measured.

This continues the [QEMU poll/expiry checkpoint](2026-12-20-erts-qemu-expiry.md).
It changes no QEMU or guest timing policy and supplies no new native-service
acceptance result. The original 20,003-ms timer failures, intermittent logger
handler removal and M5 gates remain open.

## Identified path and declared experiment

The [GLib API](https://docs.gtk.org/glib/func.poll.html) accepts millisecond
timeouts. Disassembly of the actual linked Homebrew GLib 2.90.2 establishes the
more specific implementation: `g_poll` builds descriptor sets and calls
`select$DARWIN_EXTSN`. It does not call Darwin's `poll` syscall. QEMU still calls
`g_poll` through its unchanged upward nanosecond-to-millisecond conversion.
The earlier reports' “poll span” names that API boundary, not a proven syscall.

The [predeclared plan](../../plans/erlang-m5-host-poll.md) fixed 600 rounds with
one observation of each of three backends at each of two positive durations,
plus clock-only and CPU-work controls. The 4,800 observations are complete.
Backend order rotates and duration order alternates. No failed samples or tail
events were removed. The retained pipe has no readable data during timed calls.
All 3,600 wait observations returned timeout with zero error/event fields.

The direct `select` build calls the same Darwin extension symbol found in
GLib. Direct `poll` is a comparison of a different system interface, not a drop-in
replacement qualification. The probe tests only one pipe descriptor; QEMU's
complete descriptor sets, virtual CPUs and main-loop activity are absent.
A fixed 100,000-iteration volatile integer loop and a clock-only control run
in every round. This is a declared interleaved host workload, not a claim that
the whole machine was idle.

The executable uses Clang with SDK 26.5 and deployment target 26.0, linking the
same Homebrew GLib path identified in the source-QEMU library records. It runs
on macOS 27.3 build 26C62, Darwin 27.3.0, XNU `13432.61.2~6`, ARM64 T8112.
Compiler, library hash, full build commands, linked libraries, source and symbol
disassembly are retained. The whole timed subprocess has a 30-second limit.
No priority, affinity or power settings were changed; thread QoS and kernel
scheduling events were not captured.

## Measurements

Each observation samples outer thread CPU time around inner monotonic and
raw-monotonic wall clocks. There is no allocation or printing in the sample
loop. The signed diagnostic `raw wall span − outer CPU span` estimates time
off CPU conservatively because outer CPU includes probe work outside the inner
wall bracket. Subtracting the requested duration estimates excess surviving
that subtraction. Accounting and sampling uncertainty prevent a strict physical
bound. Negative control observations remain signed rather than being clamped.

| Backend and budget | Mean excess | Median excess | p95 excess | Maximum excess | Mean outer CPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| GLib, 1 ms | 270.3 µs | 266.2 µs | 290.8 µs | 2,159.6 µs | 17.4 µs |
| Direct select, 1 ms | 300.1 µs | 264.3 µs | 304.5 µs | 14,128.0 µs | 15.4 µs |
| Direct poll, 1 ms | 161.4 µs | 148.8 µs | 192.9 µs | 1,485.4 µs | 21.0 µs |
| GLib, 2 ms | 526.5 µs | 517.7 µs | 586.0 µs | 3,738.1 µs | 19.5 µs |
| Direct select, 2 ms | 506.9 µs | 515.0 µs | 549.4 µs | 2,854.2 µs | 16.8 µs |
| Direct poll, 2 ms | 308.0 µs | 276.0 µs | 311.3 µs | 10,948.5 µs | 22.9 µs |

After subtracting outer CPU, the signed mean excess estimates are 252.9/507.0 µs
for GLib's 1/2-ms waits, 284.6/490.1 µs for direct select and 140.4/285.1 µs
for direct poll. These describe the captured process, not the exact contribution
of any component to a previous VM execution. Differences between means include
the retained long-tail observations and do not measure library overhead.

Clock-only raw spans average 0.225 µs, with 1.008 µs of enclosing CPU time;
their signed off-CPU estimate averages −0.783 µs. No control mean was subtracted
from wait results. The fixed CPU loop averages 515.448 µs of raw wall time and
497.692 µs of thread CPU, showing that the accounting clock advances under work
while retaining possible descheduling and measurement overhead.

`clock_getres` reports 1,000 ns for monotonic and 42 ns for raw/thread CPU.
Monotonic samples lie on a 1,000-ns lattice. Raw samples have a minimum positive
observed difference of 41 ns; thread CPU samples have 83 ns. Integer conversion
gives a greatest-common-divisor lattice of 1 ns for the latter streams; that is
not evidence of 1-ns physical resolution. No clock-error bound was established.

## Validation and remaining boundary

Seventeen real API/clock controls pass under UBSan and again in the timed
executable. They cover retained-descriptor readiness with an infinite budget,
negative ignored descriptors, invalid-descriptor errors, single-call signal
interruption, one absolute deadline through repeated EINTR, ordered clock-only
sampling and advancing CPU accounting. Direct poll's `POLLNVAL` and select's
`EBADF` remain distinct from timeout. Helper threads are joined before their
borrowed context or signal policy is released.

Twenty-three analyzer controls pass, including missing/duplicate records,
changed cohort/order/budget, boolean integer substitutions, reversed clocks,
readiness/error returns and preservation of negative control values. The final
reader additionally checks clock order across samples and reports signed
off-CPU excess. These analysis-only checks were added after the timed capture;
the exact capture analyzer and final reader are both archived. Reanalysis of
the complete original raw capture passes. Changed Python compilation,
new-source whitespace checks, archived replay and all preceding investigation
ledgers pass.

No Rust source or guest launcher changed in this phase. The preceding normal
native campaign's 12 fixtures, three controls and twelve corrupted-verifier
captures remain the latest normal native qualification; they were not rerun
for this standalone host probe.

| Artifact | SHA-256 |
| --- | --- |
| Host probe source | `d4ebd7b2b50d95645b270418101bbc27d3a53273c02ebd088dcf6bf1e42b0905` |
| GLib 2.90.2 library | `a3ff80d1cbca5e89e66adcd88de10f61eb54d5891476b0f766d7781473bb8991` |
| UBSan control executable | `5e540f9dd0abbf6f8d569aff4fac2d7c275fe3b257ef56ad24aeffd4caa38fad` |
| Optimized timed executable | `ed62631106df10b25e10b3878ed4e9dedf4a5a7259414c4c1466f80a6810ae8d` |
| Raw 4,800-observation capture | `d3b9ea3abaeb6827df6aa69b3501001f664fc938cc93c0d23d14b5b87cd40b5a` |

The [evidence archive](evidence/2026-12-20-erts-host-poll/) retains the declared
plan, exact manifest/raw capture, UBSan controls, final analysis, disassembly,
sources, test controls and a SHA-256 ledger. Its replay verifies complete counts,
clock order, exact arithmetic and input hashes. Executables and system libraries
are identified rather than stored in Git.

The result shows that neither QEMU timer dispatch nor lengthy userspace work is
necessary for substantial excess at this host wait boundary. It does not prove
which kernel timer policy caused it, measure timer wake-to-run latency, or
qualify a replacement backend. A follow-up timing-policy experiment needs its
own declared profile, notification/error semantics and unchanged native
workload budgets. The current guest deadline failure stays open.
