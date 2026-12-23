# Late reply after OTP retirement

On 2026-12-23 two signed replacements of the OTP RPC fixture verified
that a held reply failed after the original client retired. In each run
the generation 2 successor received the rejection result and then obtained
the original server's deployment sequence on the same connection.

| Run | Client cancelled (s) | Retirement (s) | Server rejected reply (s) | Successor joined worker (s) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 11.801892 | 11.850550 | 11.932920 | 11.938304 |
| 2 | 11.845822 | 11.914547 | 11.998394 | 12.000531 |

The times are guest serial observations. Both clients reused ASID 19
across generations. The supervisor receipt for root generation 1 and
principal `0xa4497f1c63450bbf` separates the old client from its successor.
The receipt recorded `acknowledged=true forced=false` in both runs.

## What was checked

The [original probe](2026-12-23-erts-rpc-stop.md) established acceptance
of a moved payload, client cancellation, exact worker joins and C cleanup.
Here the successor also received a signed call grant for `m4.hold`. Its
worker bound a connection and invoked opcode 2 with case 551. The original
server in ASID 18 consumed its held reply token once. It returned 42 only
when that reply attempt failed. Opcode 6 on the same connection then
returned sequence 1. The successor joined its worker and exited with
zero tracked blocks remaining.

These observations establish rejection after retirement. They leave the
first instant of rejection and the specific IPC error undetermined. The
test does not exercise a borrowed payload or concurrent reply and cancellation.
See the [lifecycle contract](../../reference/erts-lifecycle.md#replacement-with-an-accepted-native-call).

Replay rejected 41 altered traces per run, including missing rejection,
a wrong source ASID, a changed sequence, reversed reply order and an exit
before the join report. The runner rejected an ordinary idle join image
with the late reply option.

## Reproduction and evidence

Build the [two-scheduler RPC image](2026-12-23-erts-rpc-stop.md#reproduction-and-replay).
Run with a fresh output directory for each capture.

```sh
python3 ports/libc/run-tests.py --erts-late-reply --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/late"
python3 ports/erts/tests/check-stop-probe.py "$OUT/late"
```

| Signed image | SHA-256 |
| --- | --- |
| OTP predecessor | `0c8a1aae39d2273864bff17ffb4b2c59aae6d243fae8adc09e44d022239d516b` |
| Hold service | `c54cd9f88f2f782158ad22cbf60543b628eb0841d9488490c0959c5acb387266` |
| C successor | `91c772e806bc1e4a801fc76f09854bb42f44cc90fa7382b2ba6d7ea790978cdc` |

Both predecessor manifests match the [original RPC build](evidence/2026-12-23-erts-rpc-stop/SHA256SUMS).
The [late reply ledger](evidence/2026-12-23-erts-late-reply/SHA256SUMS)
covers the successor build records, source, runner versions, signing and
admission logs, serial captures and results. Run 1 used `run1-runner.py`.
Run 2 used `run-tests.py` with a stricter check of the successor's exit
line. Both passed the stricter replay. Executables and keys are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-23-erts-late-reply
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run1"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
```
