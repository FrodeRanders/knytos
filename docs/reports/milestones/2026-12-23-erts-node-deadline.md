# OTP deadline inheritance during node shutdown

On 2026-12-23 the idle and busy OTP services each received the exact
absolute deadline announced by the deployment agent. Each guest ran one
service with a signed 2000 ms deployment grace. The signed node shutdown
intent allowed 60000 ms overall and 1000 ms per phase. The shorter
phase budget put the agent's deadline first at initial dispatch.

| Service | Agent deadline (ms) | OTP deadline (ms) | Dispatch to retirement | Altered traces rejected |
| --- | ---: | ---: | ---: | ---: |
| Idle | 18497 | 18497 | 53.614 ms | 24 |
| Busy | 20068 | 20068 | 62.296 ms | 32 |

The deadlines share the kernel monotonic epoch. Intervals use differences
between guest serial timestamps. The intervals establish no latency bound.
Both the live verifier run against altered serial data and the replay
checker rejected dispatch deadlines one millisecond earlier or later
than the agent deadline. The runner also rejected the short phase option
without node shutdown and with either the stalled or partial boot image.

Both services dispatched reason 2 once, joined six workers, closed the
pollset and exited with zero tracked C blocks remaining. The busy lanes
completed 56,790 and 45,368 batches and the pending timer was cancelled.
Both receipts identified ASID 18, root generation 1 and principal
`0xa4497f1c63450bbf` with `acknowledged=true forced=false`.
Management ingress drained its held clients, the agent retired
cooperatively and QMP reported guest shutdown with QEMU exit status zero.

The [lifecycle contract](../../reference/erts-lifecycle.md#signed-node-shutdown)
distinguishes initial selection from a new deadline arriving during an
existing replacement. The latter race and pending RPC loans remain open.

## Reproduction and evidence

Use the [idle and busy node test builds](2026-12-23-erts-node-stop.md#reproduction-and-evidence)
in separate output directories. Both build manifest hashes match the
[original captures](evidence/2026-12-23-erts-node-stop/SHA256SUMS).
The signed idle image SHA-256 was
`7c299d71352d4c458be04e19eac3ad7e469f9c635504fe21af9f2b542f2bd224`.
The signed busy image SHA-256 was
`c1ad5c3dd83af83a8089584c9b1fc915a357654256b06ec779afa3b30e47bfc6`.

```sh
python3 ports/libc/run-tests.py --erts-short-node-phase --erts-node-shutdown \
  --erts-boot-probe-only --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/short"
python3 ports/erts/tests/check-stop-probe.py "$OUT/short"
```

The [evidence ledger](evidence/2026-12-23-erts-node-deadline/SHA256SUMS)
covers the signing logs, runner, verification scripts, serial captures and
results. Executables and signing keys are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-23-erts-node-deadline
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/idle"
python3 ports/erts/tests/check-stop-probe.py "$evidence/busy"
```
