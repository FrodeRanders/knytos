# Blocked OTP application during signed node shutdown

On 2026-12-23 two AArch64 guests powered off after the supervisor forced
retirement of a blocked OTP application. Each deployment agent acknowledged
its own shutdown. Neither application acknowledged cleanup.

| Run | Agent deadline (ms) | OTP deadline (ms) | Dispatch to application retirement | PSCI request (guest s) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 22514 | 19515 | 2019.420 ms | 13.946158 |
| 2 | 22414 | 19414 | 2013.065 ms | 13.874933 |

The signed deployment grace was 2000 ms. Intervals use guest serial
timestamps. The kernel deadline uses a different epoch. The receipt alone
cannot distinguish explicit force from deadline expiry. These runs
establish no timing bound.

## What was checked

The two-scheduler service reached readiness before the host submitted
generation 1 of a signed shutdown intent. The agent announced the enclosing
deadline. The original init and observer handled a single reason 2 request
and the application entered an indefinite wait in `prep_stop/1`. Both
supervisor receipts identified ASID 18, root generation 1 and principal
`0xa4497f1c63450bbf` with `acknowledged=false forced=true` before
connector shutdown. No application cleanup or worker joins are credited.

The deployment agent retired with `acknowledged=1 unacknowledged=0 forced=0`.
Both management ingress services drained held clients. QMP reported guest
shutdown following the PSCI request and QEMU exited with status zero.
Replay rejected 22 altered traces per run, including false application
acknowledgement, claimed worker joins, mismatched principal and failed agent
shutdown. The runner rejected the partial boot image for this ready-service
test. See the [node contract](../../reference/erts-lifecycle.md#signed-node-shutdown)
for the remaining cases.

## Reproduction and evidence

Build the [stalled application](2026-12-23-erts-stalled-stop.md#reproduction-and-replay)
using the pinned platform and compiler. Run this command in place of
the replacement test.

```sh
python3 ports/libc/run-tests.py --erts-node-shutdown --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/run"
python3 ports/erts/tests/check-stop-probe.py "$OUT/run"
```

Both runs reused the [replacement build manifest and fixture](evidence/2026-12-23-erts-stalled-stop/SHA256SUMS).
The unsigned ELF SHA-256 was
`5c98afc1176c3928db55d9091c8ae92b4f90079f3dd0da05af9b69d85a9a1e25`.
The signed ELF SHA-256 was
`4866b7d368d27ff885668a9f7815c744c389d708da9e1d2dfa012c090574501e`.
The [node evidence ledger](evidence/2026-12-23-erts-node-stalled/SHA256SUMS)
covers the runner, verification scripts, serial captures and results.
Executables and signing material are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-23-erts-node-stalled
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run1"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
```
