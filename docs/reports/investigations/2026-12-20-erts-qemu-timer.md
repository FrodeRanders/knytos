# ERTS host timer/GIC correlation — 2026-12-20

Conditional host/guest clock correlation places most matched lateness before
QEMU's GIC raise trace point. Across **465** qualified episodes, the mean
selected-wait-target → GIC-raise interval is **838.696–854.704 µs**. GIC raise →
IAR logging is **46.333–48.333 µs**, followed by **2.908–18.922 µs** to the
guest IRQ-branch observation. These are model-dependent bounds on observed
phase means, including trace overhead, not physical interrupt-latency guarantees.

The host-logged workload **failed its original deadline at 20,003 ms**. Its
default logger handler was removed during failure reporting, followed by domain
abort. Analyzer success retains that failed campaign outcome. Host scheduling,
QEMU timer dispatch and logging effects remain unresolved; the data do not
justify changing guest timer semantics or relaxing workload budgets.

## Scope and outcomes

The [experiment plan](../../plans/erlang-m5-qemu-timer.md) extends the
[IRQ/idle checkpoint](2026-12-20-erts-timer-irq.md) without new guest hooks.
The diagnostic unsigned ELF is unchanged: four monitored workers, 3,000 UTC
reads and 2-ms receive waits per worker, GC every 100 iterations, 6,500-ms idle
phase, 20,000-ms application deadline and 30,000-ms boot watchdog. Rust sources
and resource policy are unchanged from commit `5f9d19c3`. The runner rebuilds
the selected kernel profile; its new image identities are recorded below rather
than claiming byte-identical kernel reuse.

| Campaign | Outcome | Meaning |
| --- | --- | --- |
| Initial host-trace setup | Failed before service admission | The initial adapter rejected shared vCPU host-thread IDs; no trace event was enabled and the workload was never admitted. |
| Qualified host-logged diagnostic | **Failed: `timer_probe_timeout`**, 20,003 ms | Original deadline retained; all four latest worker checkpoints contain 2,750 waits, no worker cleanup/readiness verdict. |
| Final normal native campaign | Passed: **12 fixtures and three controls** | Host/kernel diagnostics disabled; unchanged default service ELF and original batched workload. |

The failed workload's latest mean receive waits are 4.478–4.487 ms across its
four workers. Checkpoint counts are lower bounds, not exact final iteration
counts. Failure reporting again emits `{removed_failing_handler,default}`.
Earlier failed runs remain separately preserved. This checkpoint does not close
the timer-heavy failure, logger incident, startup rollback, general pressure or
orderly native shutdown.

## Installed tracing and identity

The optional runner profile enables eight fixed timer/GIC events through QMP
immediately before signed service admission. It disables them after ready/abort
observation and before the existing stopped kernel-ring capture. QMP sockets
close on success or error; the complete guest-process owner remains through
termination on failure. The runner checks a **32-MiB observation threshold** in
its existing wait loop. This is not a hard filesystem quota: external admission
calls and gaps between checks permit overshoot, which is recorded and fails the
campaign. The actual host log is **30,643,834 bytes**, below the threshold.

The installed event catalog and executable are identified in the evidence.
Unlike the [tracing manual's example](https://www.qemu.org/docs/master/devel/tracing.html),
this installation emits UTC ISO-8601 microsecond prefixes with **no host-thread
field**. Both vCPUs report the same host-thread ID through QMP. The attempted
accelerator-thread-property read returns `DeviceNotFound`; the capture does not
establish the actual emulation thread mode. Shared IDs are retained as data and
never used to invent a CPU identity for generic timer events.

The complete host file contains:

| Event | Records |
| --- | ---: |
| Comparator write | 64,245 |
| Generic timer recalculation | 72,106 |
| Generic timer IRQ update | 200,570 |
| GIC redistributor IRQ level | 21,606 |
| GIC IAR1 read | 9,258 |

No captured TVAL or counter-offset write occurs. The parser rejects unsupported
payloads, partial lines and reversed file-order timestamps. CPU-specific GIC
payloads identify timer PPI 27. An observed low → high transition pairs with one
same-CPU IAR1 read; an unknown initial level, repeated acknowledgement or missing
edge cannot establish a pair. The full file yields 9,198 such pairs. Their
81.429-µs mean and 244.532-ms maximum cover the whole capture, including
admission/startup; they are not the matched active-cohort statistics above.

## Complete programming groups and clock model

Simple globally unique comparator writes provide no anchors because the
comparator is repeatedly reprogrammed. After observing that pattern, a declared
analysis extension qualifies complete ordered programming groups; it changes no
campaign acceptance criterion. It requires:

- The host's total write count for a comparator value equals the retained
  guest comparator-armed record count for that value.
- Every guest record identifies one LP, has a distinct timestamp, and still
  precedes that comparator value. This excludes the past-deadline prompt-rearm
  case, whose actual hardware value can differ from the queued event target.
- Exact ordinal pairing within that complete group, followed by the first
  armed record between the exact generation-owned park and idle markers.
  No nearest-time or host-thread heuristic assigns generic writes to CPUs.

There are **465** qualifying programming-group anchors among **466** qualified
idle episodes; one incomplete/ambiguous group is excluded. Each anchor brackets
one host comparator-write observation between guest park and armed observations.
The [tagged ARM helper source](https://raw.githubusercontent.com/qemu/qemu/v11.1.3/target/arm/helper.c)
places comparator-write tracing before the register update. This source-guided
ordering is not proof that the installed bottle reproduces that source build.

The analyzer tests a common constant offset between converted guest counter time
and host UTC log time. It includes the **1,000-ns host-prefix quantum**, the
captured **16-ns counter quantum** at 62,500,000 Hz, and the requirement that IAR
logging precede the guest IRQ-branch observation. The common offset lies in:

```text
[1797790640096305992, 1797790640096321000] ns
width = 15,008 ns
```

These observations are compatible with that offset model; they do not prove
constant clock drift or exclude unobserved timing behavior between anchors.
Inconsistent brackets or causal contradictions reject the entire alignment,
with no cross-clock phase estimates. Host-only GIC intervals remain a separate
observation. The supplied kernel analysis must reproduce its raw ring and
hash-matched executable before host correlation proceeds.

## Matched phases and limitations

The kernel suffix retains 16,384 of 472,368 records, with no unavailable slots.
It yields 517 complete CQ episodes: 512 deadline returns and five ready hints.
Of the deadline episodes, 466 satisfy the previous idle qualifications; 465 also
have a complete programming group and one unambiguous same-CPU GIC pair.

| Matched interval | Bounds on phase mean |
| --- | ---: |
| Selected wait target → GIC raise trace | 838.696–854.704 µs |
| Actual programmed comparator → GIC raise trace | 870.733–886.741 µs |
| GIC raise trace → IAR trace | 46.333–48.333 µs |
| IAR trace → guest IRQ branch | 2.908–18.922 µs |

The queue's earliest hardware comparator can precede this selected wait's target.
Two matched episodes consequently have a GIC raise before the selected-wait
target; they remain included. Causal rejection uses the **actual comparator**,
not an assumption that every selected event caused the interrupt.

These conditional mean ranges include timestamp quantization and shared offset
uncertainty. They must not be added as independent error bars or interpreted as
worst-case bounds. The kernel's complete qualified idle cohort observes a
905.453-µs mean target → IRQ-branch interval; the narrower 465-episode matched
subset and host phases are not individual worker/receive-window attribution.

Synchronous host logging adds substantial observation work. The previous
unlogged captures and this failed logged capture are different executions;
their individual events and timing cannot be interchanged. The evidence narrows
the remaining boundary to before GIC raise tracing. Separating host scheduling
from internal timer expiry/recalculation needs CPU-identified expiry observations
and a qualified QEMU virtual-clock sample; generic recalculation events lack the
identity needed to infer that phase from an adjacent line. No QEMU or guest
timer implementation is changed here.

## Validation and evidence

- **Eight host-control cases** pass, including partial-enable rollback, shared
  thread mapping, CPU validation, disable failure, connection failure and final
  threshold rejection.
- **Eighteen analysis controls** pass for exact grouping, cross-CPU exclusion,
  malformed/reversed data, complete/incomplete groups, counter/host quanta,
  earlier comparators, unsupported offset mutation and whole-model rejection.
- The CLI rejects host tracing without the focused kernel-trace option.
- The failed native capture passes its failure-preserving timer/kernel/host
  analyzers. Those checks do not change its campaign outcome or grant readiness.
- The final normal campaign passes **12 fixtures and three controls**, plus
  twelve corrupted clock-verifier captures. Eleven clock publications span
  13.119426 seconds. The default unsigned service ELF is byte-for-byte unchanged.
- Changed Python syntax and diff-whitespace checks pass. No Rust source changed;
  the preceding 17-group kernel qualification is retained and was not rerun.

| Artifact | SHA-256 |
| --- | --- |
| Installed QEMU executable | `2280d70539753775bd0afaeaaadfcdd8abe6f0367036410f4e1b77aa662098a1` |
| Installed event catalog | `9a51198ac4c1b379fe5f6a19ff93a099e4db4015cebe8ef95726bcaf55557fc9` |
| Same two-scheduler diagnostic unsigned ELF | `f9029c438b5414db7adab76f11537cb2a2430b9dbe130cc21ab898e8afa57814` |
| Host-logged campaign kernel | `80e2aa36a0dc5a2f89d20c2cd67081e0167dbccee6e60fe9c57242785b0659ce` |
| Host trace, uncompressed | `4fade2c67b4ee06faeac01ea234fc918bf636d6d107b0c8ee2b6dce04b4b1f39` |
| Kernel trace, uncompressed | `4c1b83b81266b39721c50ad523e0d9e8ea0fe66dd2d25d617676bfe0e511f667` |
| Unchanged default unsigned ELF | `53bd69866210b9aa4e64c078343d87be3cf696591c583c57fdd6c6292796d69b` |
| Final normal campaign kernel | `9a82cd18f29334bc9aa28b2e2d542599a196010e71f4543c734fef3bf1e4cc7b` |

The [evidence directory](evidence/2026-12-20-erts-qemu-timer/) retains both failed
campaigns separately from the successful normal run, compressed exact manifests
and raw traces, serials, diagnostics, controls, declaration snapshots, final
sources and a SHA-256 ledger.
[Validation metadata](evidence/2026-12-20-erts-qemu-timer/validation.json) records
commands and input identities. The initial rejected adapter's source was not
separately snapshotted; its recorded hash, assertion and QMP CPU data preserve
the setup failure's evidence. Final sources cover the working adapter/analyzer.
Executables, complete generated trees and development credentials are not
archived. Raw replay can use the snapshot analyzer's `analyze` function; full CLI
replay also requires the hash-matched kernel ELF and symbol map.

Native campaigns retain QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, 64-MiB
development disks and `erts_kernel.rs`. OTP/picolibc pins and the 5,000/1,250-ms
clock age/refresh policy remain unchanged. M5 and the original intermittent
deadline failure remain open.
