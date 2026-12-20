# ERTS M5: QEMU poll and virtual-timer expiry

The source-built diagnostic run places nearly all observed comparator-to-callback
delay at the main-loop poll boundary. In **451 exact CPU/comparator matches** to
qualified guest idle waits, callback lateness averages **848 µs**. Positive-timeout
rounding contributes 529 µs, poll-span overrun contributes 429 µs, and a signed
request-versus-remaining-time term contributes −116 µs. Work after poll return
contributes about **5.5 µs**. These components sum per observation; they are not
independent causal estimates or proof of host scheduler behavior.

Both the unmodified source baseline and diagnostic workload **failed at 20,003 ms**
under the original budgets. The final normal installed-QEMU clock-refresh campaign
passed. M5's intermittent timer deadline failure remains open. This checkpoint
adds observations without changing guest waits, QEMU timeout policy or readiness.

## Execution profiles and preparation

The [declared plan](../../plans/erlang-m5-qemu-expiry.md) follows the
[installed-emulator timer/GIC checkpoint](2026-12-20-erts-qemu-timer.md).
Installed binary disassembly shows `qemu_poll_ns` converting positive nanosecond
timeouts upward to whole milliseconds before `g_poll`. The official QEMU 11.1.3
source implements the same conversion. The source build has `CONFIG_PPOLL`
undefined. No zero-timeout polling substitute was introduced.

The source archive came from `https://download.qemu.org/qemu-11.1.3.tar.xz`.
Extraction excluded one unsafe absolute symlink in unused EDK2 host headers;
its exact member and rejection are recorded. The archive was identified by hash;
no upstream signature verification was performed. An additional wheel 0.45.1
was supplied to the private offline build environment. Global tools and the
installed QEMU were retained.

Initial offline setup lacked the wheel; another configuration lacked the FDT
library search path. The default macOS 27.3 SDK then rejected obsolete Apple
paravirtual graphics APIs even in the headless build. The successful baseline
and diagnostic used Clang, SDK 26.5, deployment target 26.0, Homebrew library and
pkg-config directories, `aarch64-softmmu`, log tracing, system FDT and slirp.
Configuration and compiler records are archived. Rust, documentation, guest
agent, tools and the selected UI backends were disabled.

An initial diagnostic regeneration selected MacPorts dependencies and failed
linking libiconv. Clearing Meson's dependency cache with the explicit Homebrew
pkg-config environment restored the baseline dependency selection. Final build
options compare equal and runtime library lists compare equal apart from the
executable path. Failed setup/build excerpts and full-log identities remain
separate from successful build records. Full warning-heavy build logs and full
generated trees are not archived.

This source build is a separate execution profile from the installed bottle.
Neither its precise timings nor the effect of instrumentation can be transferred
to the bottle by comparing one run of each. No compilation ran concurrently with
either timed source-build workload.

## Probe and qualification

The identity-gated [patcher](../../../ports/erts/qemu-probe/apply.py) adds
read-only hooks around the existing poll, before/after the existing timer batch,
and at virtual-timer callback entry before recalculation. It records the actual
requested timeout, unchanged millisecond conversion, poll result/error and
explicit virtual/monotonic samples. The callback records CPU index, comparator,
offset and counter period. It retains timing scalars only, with at most 16
callbacks per thread-local poll epoch. Formatting is deferred until the timer
batch finishes. Unknown thread context, overflow, incomplete slots and invalid
clock/phase order cannot qualify an episode. Hooks preserve `errno`.

QMP enables only two probe events before service admission, then disables them
before stopped kernel capture. The 6,848,284-byte log remains below the monitored
32-MiB rejection threshold. Publication still perturbs subsequent execution;
the threshold is monitored, not a hard allocation bound.

The [reader](../../../ports/erts/tests/check-qemu-expiry.py) uses explicit
same-domain sample fields. UTC log prefixes are provenance only. It reproduced
32,626 complete poll epochs and 7,848 qualified callbacks; two callbacks had no
matching thread-local context. Of the qualified callbacks, 7,300 crossed their
comparator during a positive timeout return. Others remain separate: 331 ready
returns, 204 zero-timeout returns, ten already-due comparators and three
comparators reached after poll return. Readiness is not a timeout.

The bounded guest ring retains 16,384 of 478,187 records without unavailable
slots, including 508 complete deadline episodes and 454 qualified idle intervals.
Every qualified idle interval has one unique CPU/comparator callback match;
451 also meet the positive-timeout crossing condition. Matching uses the parked
LP and acknowledged IRQ comparator, counter period and callback-before-IRQ
ordering. It never uses nearby timestamps to guess CPU identity. The remaining
three matches stay outside the phase-decomposition cohort.

Let `B`/`E` be poll begin/end virtual time, `R` the requested timeout, `M` its
rounded millisecond duration, `D` the actual comparator deadline, `T` timer-batch
entry and `C` callback entry. The exact arithmetic is:

`C − D = (M − R) + [R − (D − B)] + (E − B − M) + (T − E) + (C − T)`.

The signed alignment term accounts for the relation between the selected
comparator and a timeout calculated earlier, potentially for another source.
It is not a measured negative duration. Poll-span overrun encloses clock reads,
the call boundary, OS waiting and possible scheduling delays; it does not isolate
any one of them.

| Observed component | Mean, 451 matched crossings | Mean, all 7,300 crossings |
| --- | ---: | ---: |
| Upward timeout rounding | 529.1 µs | 525.5 µs |
| Request minus remaining comparator time | −115.7 µs | −102.7 µs |
| Poll span beyond rounded duration | 429.3 µs | 498.5 µs |
| Poll return to timer-batch entry | 2.4 µs | 3.9 µs |
| Timer-batch entry to callback | 3.0 µs | 2.2 µs |
| Comparator to callback | 848.1 µs | 927.4 µs |

For the matched crossings, median comparator lateness is 851 µs, p95 is
1,364 µs and maximum is 1,767 µs. Companion monotonic poll overrun averages
429.4 µs. Statistics describe this bounded execution, not worst-case guarantees
or attribution of every Erlang receive window.

Both clock sample streams lie on an observed 1,000-ns lattice, with a minimum
positive observed difference of 1,000 ns. QEMU's POSIX clock path selects
`clock_gettime(CLOCK_MONOTONIC)` when available. Nanosecond field units and the
guest's 16-ns counter period do not prove physical sampling precision. The
lattice observation supplies neither a clock-error bound nor submicrosecond
accuracy; table rounding does not add such a claim. This direct-clock analysis
does not reuse the previous report's conditional UTC/guest offset model.

## Workload outcomes and validation

Both source runs used the unchanged two-scheduler diagnostic service ELF,
two Cortex-A710 vCPUs, 512 MiB RAM, 64-MiB development disks, `erts_kernel.rs`,
and 6,500/20,000/30,000-ms idle/application/boot budgets. Each kernel was rebuilt
from the same source profile and identified separately. OTP/picolibc pins and
5,000/1,250-ms clock age/refresh policy remain unchanged.

The baseline's last per-worker receive means were 4,574.739–4,598.879 µs;
the diagnostic's were 4,638.476–4,651.664 µs. Both timed out with worker progress
at 2,750 reads. These distinct executions do not quantify instrumentation cost.
Failure-preserving analyzers passed; neither run earned readiness, completed
managed-worker cleanup or qualified orderly VM shutdown.

Seven hosted C probe groups pass under UBSan, including disabled hooks, deferred
publication/errno, foreign threads, bounded overflow, concurrent epoch identity,
phase failures and upstream positive/zero/infinite conversion boundaries.
Twenty-one new analysis controls, nine CLI identity/profile rejection controls,
nine adapter lifecycle/profile controls, eighteen preceding host-analysis
controls and 32 kernel-analysis controls pass. Final CLI checks additionally
bind the catalog, protocol and poll backend to the diagnostic build record;
those pre-admission guards were added after the native captures. The exact
runner used for the captures is archived alongside final sources.

The normal installed-QEMU campaign passes **12 fixtures and three controls**;
all **12 corrupted clock-verifier captures** reject. Eleven clock publications
span 13.111350 seconds under the unchanged five-second age limit, with exact
worker and boot-worker completion correlation. This successful repeat does not
explain or close either failed timer campaign. Changed Python syntax and
whitespace checks pass. No Rust source changed, so the preceding native kernel
qualification was retained rather than repeated.

## Artifact identities and remaining boundary

| Artifact | SHA-256 |
| --- | --- |
| Official source archive | `5a8289c7940dc77d3873c81a6c29ba3afe1446fc9d36e77fa1658cdbecb84b22` |
| Source baseline QEMU | `b032ef2bbf1eb5cb9ff480178366de95ec3fab6e7e2b435e76ca6ebf89809808` |
| Diagnostic QEMU | `5aaf3118dbf5ffd88e7c17faddd555320e1d4decbfeb61c114c21c59d53a2ffa` |
| Diagnostic service ELF | `f9029c438b5414db7adab76f11537cb2a2430b9dbe130cc21ab898e8afa57814` |
| Baseline kernel | `ccb06e1724aefb8ef87d22dfb3c07828b059fdf607b702af472c044de23324e5` |
| Diagnostic kernel | `b8fde614bc33d443c7fdf2ad77fa6708d85c6b8457eb10b5b972424f0015ceb9` |
| Diagnostic host trace, uncompressed | `e2f14669ff1f68387c6e0441659a7198ac93099710a627a07bf9467751c9a74f` |
| Diagnostic kernel ring, uncompressed | `73d5177195d9ebcbdbbbd75500fab46da582be2d234d30772a53d9d324f4f2c8` |
| Normal service ELF | `53bd69866210b9aa4e64c078343d87be3cf696591c583c57fdd6c6292796d69b` |
| Final normal kernel | `7301bad18939f5e95231fa08436d9fa6cf29144b778bca7e4e1fc4779b1b1cf6` |

The [evidence archive](evidence/2026-12-20-erts-qemu-expiry/) retains separate
run manifests/serials, compressed raw traces and analysis, build/configuration
records, source patch, input identities, final source snapshots, controls and
a SHA-256 ledger. Its replay check reproduces the phase/cohort results from
archived raw records. Full CLI replay additionally needs the identified kernel
ELF/symbol map. Executables, complete upstream archive/build trees, full noisy
build logs and development credentials are not retained in Git.

The next unresolved boundary is the poll span itself: distinguish OS wait
behavior, host scheduling and measurement overhead with an explicitly declared
execution profile before testing a timing-policy change. The source evidence
does not establish the performance of a higher-resolution wait implementation.
Synchronous UTC query latency, pressure, asynchronous refresh and correction
accuracy also remain open.
