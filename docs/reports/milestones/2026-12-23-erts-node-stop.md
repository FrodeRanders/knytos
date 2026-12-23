# Signed whole-node shutdown with OTP

On 2026-12-23 one idle and one busy OTP deployment passed signed node
shutdown in separate AArch64 guests. Each service was ready when the host
submitted generation 1 of a signed shutdown intent. The deployment agent
received an enclosing deadline. ERTS dispatched reason 2 once, using a
positive deadline within that limit. The deployment grace was 2000 ms.

| Capture | Agent deadline (ms) | OTP deadline (ms) | Dispatch to receipt | C blocks released | Altered traces rejected |
| --- | ---: | ---: | ---: | ---: | ---: |
| Idle run 2 | 22521 | 19527 | 41.080 ms | 1712 | 22 |
| Busy run 1 | 24716 | 21719 | 65.454 ms | 1713 | 30 |

Intervals use differences between guest serial timestamps. Their origin
differs from the kernel deadline epoch. These observations establish no
latency bound.

Both applications stopped through the original init and observer. The busy
lanes completed 70,733 and 54,191 batches and stopped in reverse order.
Both runtimes joined six workers. The busy runtime then cancelled its pending
timer. Pollset closure and C exit with zero remaining blocks preceded
node acknowledgement. The supervisor recorded ASID 18, root generation 1,
principal `0xa4497f1c63450bbf`, `acknowledged=true forced=false` before
the agent moved on to connectors.

Both management ingress services drained held clients. The deployment
agent retired cooperatively. QMP reported guest shutdown following the
PSCI power-off request and QEMU exited with status zero. There was no
successor deployment. The [lifecycle contract](../../reference/erts-lifecycle.md#signed-node-shutdown)
limits these results to the two driverless applications. In particular,
the pending timer exercises no borrowed RPC buffer.

## Failed idle run 1

The original host check counted the prefix `BEAM stop dispatch` twice.
It matched both the request at 11.866286 s and `BEAM stop dispatcher drained`
at 11.901425 s. The guest recorded acknowledged retirement at 11.917997 s
and PSCI power-off at 11.956250 s. The host rejected the trace after
shutdown. Matching a space after `dispatch` distinguishes those records.
The corrected verifier accepted that sequence offline. The failed result
remains separate from idle run 2, which used the same signed executable.

## Reproduction and evidence

Use the [platform prerequisites](2026-12-22-erts-otp-stop.md#reproduction-and-evidence)
and pinned OTP compiler. Build the [idle](2026-12-22-erts-native-join.md)
or [busy](2026-12-22-erts-busy-stop.md) join image in a fresh output directory
for each profile. Run the following in place of the replacement test.

```sh
python3 ports/libc/run-tests.py --erts-node-shutdown --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/run"
python3 ports/erts/tests/check-stop-probe.py "$OUT/run"
```

| Image | SHA-256 |
| --- | --- |
| Idle unsigned | `85e320fc4ebda9106a826635c599c83cf36627bacff06c0881cbd3079e7be18e` |
| Idle signed | `7c299d71352d4c458be04e19eac3ad7e469f9c635504fe21af9f2b542f2bd224` |
| Busy unsigned | `640414e573639a9ee12447351ed701ebe0dd8b102a4a34de03ab2b0024e822b9` |
| Busy signed | `c1ad5c3dd83af83a8089584c9b1fc915a357654256b06ec779afa3b30e47bfc6` |

The [ledger](evidence/2026-12-23-erts-node-stop/SHA256SUMS) covers build
manifests, results, serial captures and verification scripts. The idle
manifest captured the runner from `d75b12d7`. The busy manifest captured
`failed-runner.py` used for idle run 1. Both passing runs used the corrected
`run-tests.py`. Executables and signing material are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-23-erts-node-stop
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/idle/run2"
python3 ports/erts/tests/check-stop-probe.py "$evidence/busy/run1"
```
