# M5 host/emulator timer latency

## Decision and scope

The 2026-12-21 deferral ended with the 2026-12-26
[Darwin main-loop comparison](erlang-m5-darwin-poll.md). The optional QEMU
11.1.3 build addresses the observed host wait overhead in a bounded profile.
The [native results](../reports/investigations/2026-12-26-erts-darwin-poll.md)
retain the original budget and the earlier failures. General latency and
fairness remain open.

The timer-per-read fixture requests 2-ms waits in four workers, each performing
3,000 UTC reads, with periodic GC after a 6,500-ms idle phase. Measured receive
means near 4.6 ms accumulate beyond its unchanged 20,000-ms application budget.
The boot watchdog remains 30,000 ms. The normal batched clock-refresh workload
passes with eleven publications over approximately thirteen seconds and exact
managed/native worker completion correlation. These workloads have different
contracts; passing the batched workload does not qualify timer-per-read latency.

The integrated diagnostic completed in 17,200 ms with the Mach wait and
19,784 ms with the matching upstream wait. The combined change removes a
second whole-millisecond rounding step at QEMU's main loop and requests
minimal host coalescing for short waits. The guest still has millisecond
timer and wait boundaries. The installed emulator retains its own behavior.

## Findings to retain

| Boundary | Observation and limit |
| --- | --- |
| Kernel wait semantics | One absolute counter deadline is now retained through preparation and unrelated wakes. Keep this correctness fix; do not restore millisecond rebasing. |
| ERTS waits | Bounded argument/duration samples separate requested rounding from additional elapsed time. Worker measurements do not identify every backend episode. |
| Guest IRQ/idle | Qualified idle intervals place most sampled excess before the acknowledged timer branch. They do not prove physical sleep entry or vector-entry timing. |
| Installed QEMU host/GIC | Conditional cross-clock brackets place most matched excess before GIC raise tracing. UTC prefix quantum and alignment assumptions limit that model. |
| Source QEMU poll/expiry | Exact CPU/comparator epochs separate rounding, poll-span overrun and small post-poll dispatch. The December 20 unmodified source baseline and trace build both failed at 20,003 ms. |
| Linked GLib | The identified `g_poll` implementation calls Darwin select; “poll span” is not proof of the native poll syscall. |
| Standalone host waits | Substantial excess recurs outside QEMU with little thread CPU time. Kernel waiting and wake-to-run scheduling remain combined. |
| Standalone host timer policy | Absolute Mach one-shot timers requesting `NOTE_CRITICAL` averaged 42–59 µs late versus 286–887 µs for default timers in that profile. Millisecond tails and negative paired differences remain. |
| QEMU integration | Requesting the absolute one-shot alongside GLib interests reduced mean observed receive time from 4.323 to 3.483 ms in the two-scheduler diagnostic pair. Nine of 12,000 modified waits took at least 8 ms. |

The original timer failures, intermittent failure-report logger removal and
the separate startup-rollback signal-queue fault remain distinct. Do not assign
the latter incidents to host performance without causal evidence. UTC sample
correction accuracy, synchronous query latency, sustained pressure and general
native shutdown retain their own acceptance obligations.

## Durable evidence and inputs

The historical reports preserve failed campaigns separately from passing
repeats and give exact input identities, commands and measurement limitations:

1. [Continuation and unchanged-image failures](../reports/investigations/2026-12-19-erts-continuation.md).
2. [Receive-wait and query measurements](../reports/investigations/2026-12-19-erts-timer-latency.md).
3. [Counter-deadline fix and guest stages](../reports/investigations/2026-12-20-erts-wait-stages.md).
4. [IRQ/idle qualification](../reports/investigations/2026-12-20-erts-timer-irq.md).
5. [Installed QEMU timer/GIC correlation](../reports/investigations/2026-12-20-erts-qemu-timer.md).
6. [Source QEMU poll/expiry](../reports/investigations/2026-12-20-erts-qemu-expiry.md).
7. [Standalone host waits](../reports/investigations/2026-12-20-erts-host-poll.md).
8. [Darwin timer-policy comparison](../reports/investigations/2026-12-20-erts-host-timer-policy.md).
9. [Darwin QEMU integration and native matrix](../reports/investigations/2026-12-26-erts-darwin-poll.md).

Each report links version-controlled raw captures, manifests, sources, controls
and checksum ledgers. The three latest archives have standalone `replay.py`
entry points; use `python3 -B` so replay does not add cache files to an archive.
Raw replay does not substitute for the original executable/idle-loop-byte
qualification where the archived reader explicitly depends on a captured PC.

The December 19–20 campaigns used these inputs. The integration report
records the rebuilt pair and changed installed QEMU and GLib separately.

| Input | Identity |
| --- | --- |
| OTP 29.1.2 | `d199a49a01a2079afb6f2c5c9ae047cd4555e68d` |
| Picolibc | `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff` |
| Diagnostic service ELF SHA-256 | `f9029c438b5414db7adab76f11537cb2a2430b9dbe130cc21ab898e8afa57814` |
| Normal clock-refresh ELF SHA-256 | `53bd69866210b9aa4e64c078343d87be3cf696591c583c57fdd6c6292796d69b` |
| Installed QEMU 11.1.3 SHA-256 | `2280d70539753775bd0afaeaaadfcdd8abe6f0367036410f4e1b77aa662098a1` |
| Source baseline QEMU SHA-256 | `b032ef2bbf1eb5cb9ff480178366de95ec3fab6e7e2b435e76ca6ebf89809808` |
| Source diagnostic QEMU SHA-256 | `5aaf3118dbf5ffd88e7c17faddd555320e1d4decbfeb61c114c21c59d53a2ffa` |

Source-build compiler/SDK, dependencies, patch and archive hashes are retained
in its evidence. MacOS 27.3, Homebrew GLib 2.90.2, two Cortex-A710 vCPUs,
512 MiB RAM, 64-MiB development disks and `erts_kernel.rs` describe the native
campaigns. The host timer-policy run captures requested QoS 33, but earlier
host runs did not capture QoS; their timing differences cannot establish a QoS
cause. Temporary build paths are conveniences, not durable dependencies.
Full executables/source trees and development credentials are not archived:
rebuild missing binaries from the recorded inputs and verify their identities
or declare a new execution profile. Do not silently substitute later tools.

## Acceptance for further changes

Apply these criteria to each new host or emulator profile. Recurring
correctness, deadline-extension, ownership or cleanup failures require
investigation under their own contracts.

1. Reproduce the original workload/budgets with identified uninstrumented
   inputs. Keep each failed or intermittent run separately.
2. Declare any new QEMU backend or host-policy experiment before timing.
   Preserve readiness, errors, EINTR, one original deadline, complete operation
   ownership, cancellation and confirmed disposal. A timer notification is a
   hint; no busy-spin or zero-timeout workaround qualifies readiness.
3. Qualify actual integration semantics and both default/experimental profiles.
   Hosted flag comparisons alone cannot establish VM behavior. Keep the
   installed emulator intact and record source/binary/configuration identities.
4. Run original native deadline workloads and normal regressions, retaining
   exact worker completion, rejection and retirement evidence. Define the
   repetition/pressure matrix before observing outcomes; a single passing
   repeat does not close an intermittent failure.
5. Update current acceptance dispositions only for the demonstrated scope.
   Do not relax application budgets or claim hardware portability, UTC
   correction accuracy, fairness or cooperative shutdown from host timing wins.

The [lifecycle contract](../reference/erts-lifecycle.md) tracks cooperative
shutdown independently. The timer matrix exercises forced replacement.
