# ERTS timer IRQ and idle-interval attribution — 2026-12-20

Bounded traces place most sampled timer lateness before the acknowledged
AArch64 timer branch. That branch reaches event selection in about **6–7 µs**.
In 468 further qualified intervals, a pre-WFI idle marker preceded the target
by 1.996 ms on average, no intervening acknowledged IRQ was recorded, and the
timer branch began **0.817 ms after the target**. This narrows the
[earlier target-to-selection measurements](2026-12-20-erts-wait-stages.md).

The observation spans idle trace publication, unmask/WFI execution, unobserved
exception entry/register saving and GIC acknowledgement. It does not isolate
host scheduling, QEMU timer/injection behavior or exact hardware assertion and
sleep-entry times. No timer policy, timeout unit, admission allowance or workload
budget changed. The original intermittent timer-heavy failure remains open.

## Fixed runs and outcomes

The [declared plan](../../plans/erlang-m5-timer-irq.md) adds only bounded
diagnostic records and offline analysis. Both focused runs use the same
two-scheduler diagnostic service ELF as the preceding checkpoint: four monitored
workers, 3,000 UTC reads and 2-ms receive waits per worker, GC every 100
iterations, 6,500-ms idle phase, one **20,000-ms** application deadline and
independent **30,000-ms** boot watchdog.

| Profile | Application outcome | Elapsed | Complete deadline CQ episodes | Qualified timer-IRQ episodes |
| --- | --- | ---: | ---: | ---: |
| Timer-IRQ/selection records | Ready | 19,944 ms | 527 | 497 |
| Added idle/other-IRQ records | Ready | 19,909 ms | 504 | 473 |

Each retained suffix also contains one complete ready-hint CQ return, excluded
from deadline timing. The successful campaigns correlate all four managed
worker exits with native process-local cleanup, init's exact normal boot-worker
completion, forced/unacknowledged signed retirement and a successful C successor.
Orderly native shutdown remains unqualified. The earlier failed original-image
repeats and failed trace workload retain their separate outcomes and evidence;
these two finite passes do not close deadline failure, default logger-handler
removal or the earlier startup-rollback incident.

## IRQ branch and selection

The timer marker follows GIC acknowledgement and read-only sampling of the
actual virtual comparator, control register and interrupted ELR. Scan markers
enclose the existing captured-cutoff/due-prefix selection. Complete same-LP
intervals establish which IRQ contains a scan; an adjacent IRQ is insufficient.
The analyzer retains exact thread/generation/deadline identities inside each
complete CQ episode, as in the earlier checkpoint.

| Interval | First run mean | Second run mean |
| --- | ---: | ---: |
| Target → acknowledged timer branch | 807.833 µs | 816.499 µs |
| Timer branch → captured cutoff | 3.487 µs | 3.698 µs |
| Cutoff → selected event | 2.716 µs | 2.907 µs |
| Target → selected event | 814.037 µs | 823.104 µs |

These means cover the qualified 497 and 473 episodes respectively. First-run
target-to-branch p95/max are 1.322/1.907 ms; second-run p95/max are
1.311/1.606 ms. Stage percentiles or maxima must not be added across episodes.

In the first run, 28 additional deadline episodes have a comparator past the
event target and two are observed non-IRQ scans. The second run has 26 changed
comparators and five non-IRQ scans. Those cases remain separate; this report
does not attribute their delay to the qualified IRQ path. Comparator sampling
observes the current hardware target, without reconstructing why it changed.

Both rings retain 16,384 records, from totals of 466,538 and 471,744 respectively.
Older records were overwritten; neither retained suffix has unavailable slots.
The first suffix starts inside two IRQ intervals, and the second inside one
scan. Incomplete context is excluded from attribution. These are bounded
diagnostic observations, not a worst-case latency guarantee or cleanup proof.

## Qualified idle intervals

Of the first run's 497 qualified IRQ episodes, 494 interrupted
`lp_idle_loop + 568`, immediately after its `WFI`. The remaining three PCs are
outside that kernel function. A second run adds an idle marker immediately
before the existing unmask/WFI block and begin/end records for other acknowledged
IRQ branches, including the early SMMU return path.

The offline analyzer resolves the unique idle-loop symbol in the hash-matched
ELF and verifies these executable instructions, rather than assuming a PC:

```text
0xffffffff80097584  msr DAIFClr, #0xf
0xffffffff80097588  wfi
0xffffffff8009758c  next instruction / observed interrupted PC
```

For each qualified interval it requires:

- The exact IRQ PC immediately after the verified block.
- The latest same-LP idle marker after park publication and strictly before
  the target; the comparator is still in the future at that marker.
- Matching comparator values at idle and IRQ, no later than the event target.
  The timer is enabled/unmasked at idle and enabled/unmasked/pending at IRQ.
- No intervening acknowledged timer or other IRQ record. Missing or ambiguous
  context never substitutes for an uninterrupted idle observation.

The second capture yields **468** such intervals:

| Interval | Mean | p50 | p95 | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Idle marker → target | 1.996 ms | 1.816 ms | 2.843 ms | 2.893 ms |
| Target → acknowledged timer branch | 0.817 ms | 0.818 ms | 1.311 ms | 1.606 ms |
| Idle marker → acknowledged timer branch | 2.814 ms | 2.709 ms | 4.088 ms | 4.451 ms |

The minimum marker-to-target lead is 6 µs. The marker precedes its atomic trace
publication and the actual unmask/WFI instructions, so these numbers do not
prove that every CPU had entered hardware sleep before its target. The matching
interrupted PC and absent intervening acknowledged IRQ narrow the observed
guest path without providing a hardware sleep acknowledgement.

The other 36 deadline episodes retain explicit exclusions: 31 unqualified
timer-IRQ cases (26 comparator changes, five non-IRQ scans), two different PCs,
two idle markers outside the park/target interval and one idle-comparator
mismatch/order case. Full episode data, including captured DAIF and comparator
state, remain in the
[analysis](evidence/2026-12-20-erts-timer-irq/idle-trace-checker.json).

The measured scan path is small in these captures. The next causal boundary is
the host/emulator/exception-entry interval before acknowledged timer service.
The installed QEMU exposes `arm_gt_*` and GIC trace events, catalogued in the
evidence. Correlating their clock domains and bounding trace-output perturbation
requires a separate declared experiment; no QEMU event trace was executed here.
These results do not justify changing guest scheduling or timer semantics.

## Implementation and validation

All new kernel hooks use the existing fixed `scheduler_trace` ring and compile
out of normal kernels. They read timer/ELR/DAIF registers without writing them,
create no owners, allocations, registrations or timers, and emit no hot-path
serial output. The original CQ owners, counter deadlines, sponsorship, IRQ
policy and explicit cancellation remain intact. Post-verdict debugger capture
restores QEMU's previous run state and supplies no cleanup authority; it can
perturb later replacement qualification.

The analyzer adds explicit `--timer-irq` and `--idle-wait` options. Base analysis
replays the earlier archived trace identically. Final validation passes:

- **32 synthetic controls** for base phase arithmetic, identity, ring coverage,
  IRQ/scan correlation, cross-LP separation, comparator ordering, idle boundaries
  and intervening IRQ rejection.
- **Three executable controls** rejecting the wrong ELF architecture, a missing
  idle symbol and a missing unmask/WFI instruction block.
- The normal release kernel's **17 registered groups**, two LPs, no network,
  original 120-second runner budget, including the absolute-watchdog regression.
- The full normal native campaign's **12 fixtures and three controls**, plus
  twelve corrupted clock-verifier captures. Eleven clock publications span
  13.136224 seconds. The unchanged default unsigned ELF retains diagnostics off.
- Workspace formatting, changed Python syntax and diff-whitespace checks.

Unchanged clock-policy, C wait-probe and lifecycle tests retain their earlier
qualification; they were not rerun for these trace-only changes.

## Artifact identities and retained evidence

| Artifact | SHA-256 |
| --- | --- |
| Same two-scheduler diagnostic unsigned ELF, both focused runs | `f9029c438b5414db7adab76f11537cb2a2430b9dbe130cc21ab898e8afa57814` |
| Initial IRQ/scan kernel | `028edaed68fc67285665b7d5761f40c894aa52c10e00e5543f74599d57483f87` |
| Added idle/other-IRQ kernel | `fe46afa303dca07e6f8d9d785ba1c3c4849dc9d061e33caf7a1f9b914f310bfb` |
| Unchanged default unsigned ELF | `53bd69866210b9aa4e64c078343d87be3cf696591c583c57fdd6c6292796d69b` |
| Final normal campaign kernel | `6e4d256fdd0168d8eb2da9827b956d2abb75b341c7e8eb480c6eb8e78a74d705` |

The [evidence directory](evidence/2026-12-20-erts-timer-irq/) preserves raw
serials, compressed exact build/run manifests and trace rings, debugger capture
and disassembly output, verifier/control results, pre-run plans, final source
snapshots and a SHA-256 ledger.
[Validation metadata](evidence/2026-12-20-erts-timer-irq/validation.json) identifies
commands, inputs and every campaign outcome; the kernel-suite record includes
its separate image identity. The intermediate first-run source tree was not
separately snapshotted. Its exact kernel identity, trace and disassembly are
retained; the source snapshots cover the final hooks. Executables, complete
generated trees and development credentials are not archived. Raw trace replay
uses the snapshot analyzer's `analyze` function; full CLI replay additionally
requires the hash-matched kernel ELF and symbol map.

All native runs retain QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, 64-MiB
development disks and `erts_kernel.rs`. OTP remains pinned to
`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, picolibc to
`2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`. Clock age/refresh remain
5,000/1,250 ms. M5 and its original intermittent failure remain open.
