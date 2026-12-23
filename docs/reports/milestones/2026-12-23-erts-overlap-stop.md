# Node shutdown during OTP replacement

On 2026-12-23 two AArch64 guests admitted a generation 2 replacement
before receiving a signed node shutdown. In both runs the original
service adopted the earlier node deadline, completed a single stop sequence
and retired cooperatively. Neither guest launched the admitted successor.

| Run | Replacement deadline (ms) | Agent deadline (ms) | Updated OTP deadline (ms) | Reduction (ms) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 26884 | 22763 | 22763 | 4121 |
| 2 | 26933 | 22873 | 22873 | 4060 |

## Observations and limits

The deployment grace was 10000 ms. After admission the host waited for
entry into `prep_stop/1` before submitting node shutdown with a 60000 ms
node budget and 5000 ms phase budget. The application delayed its return
for two seconds. In each trace the agent announced its deadline during
this interval. Startup recorded reason 2 after the callback resumed and
before the six-worker join record. The original reason 1 dispatch and
the linked observer's stop request each appeared once.

The observed update establishes deadline shortening at a later checkpoint.
It does not establish immediate notification while the callback is held.
The [lifecycle contract](../../reference/erts-lifecycle.md#node-shutdown-during-replacement)
also leaves the opposite deadline ordering and borrowed RPCs open.

Both node receipts identified ASID 18, root generation 1 and principal
`0xa4497f1c63450bbf` with `acknowledged=true forced=false`.
Management ingress drained its held clients, the agent retired cooperatively
and both guests powered off through PSCI. QMP recorded guest shutdown
and both QEMU processes exited successfully.

Replay rejected 29 altered traces per run, including a duplicate update,
a retained later deadline, a second stop request and an unexpected launch.
The builder rejected the ordinary same-name module and a conflicting busy
fixture selection.

## Reproduction and replay

Use the [platform prerequisites](2026-12-22-erts-otp-stop.md#reproduction-and-evidence)
with a fresh output directory and pinned OTP compiler.

```sh
mkdir -p "$OUT/ebin"
cp ports/erts/tests/stop_service.app "$OUT/ebin"
erlc +deterministic +no_debug_info +no_line_info -DOVERLAP_STOP \
  -o "$OUT/ebin" ports/erts/tests/stop_service.erl
python3 ports/erts/build-boot-probe.py --platform-build "$PLATFORM" \
  --workload service --application-dir "$OUT/ebin" --normal-schedulers 2 \
  --overlap-stop-probe --output "$OUT/build"
python3 ports/libc/run-tests.py --erts-node-shutdown --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/run"
python3 ports/erts/tests/check-stop-probe.py "$OUT/run"
```

The unsigned ELF SHA-256 was
`617499c04de28682a3487fa9fff1c511f292bc973541c8e4237b4bf83985e8f0`.
Both signed predecessors had SHA-256
`2c3ccd8368db187c5aaeae741a341d3c08b4a42f5fa66d3b439f08ecb977fe01`.
The [evidence ledger](evidence/2026-12-23-erts-overlap-stop/SHA256SUMS)
covers the build manifest, fixture, runner versions, signing and admission
logs, serial captures and results. The manifest captured the runner from
`f4e75ec8`. Run 1 used `run1-runner.py`. Run 2 added explicit marker counts
in `run-tests.py`. Both captures passed the stricter checks. Executables
and signing keys are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-23-erts-overlap-stop
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run1"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
```
