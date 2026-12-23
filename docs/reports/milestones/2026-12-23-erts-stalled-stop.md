# Forced retirement during a stalled OTP shutdown callback

On 2026-12-23 two signed replacements of the same ready OTP service
completed while its application was blocked in `prep_stop/1`. Both
supervisor receipts recorded `acknowledged=false forced=true`. Each
generation 2 C successor launched after retirement and passed case 0
with exit 0 and zero remaining blocks.

| Run | Dispatch (s) | Callback entry (s) | Absolute deadline (ms) | Retirement (s) | Dispatch to retirement |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 11.271852 | 11.279942 | 18940 | 13.295366 | 2023.514 ms |
| 2 | 11.314168 | 11.321936 | 18939 | 13.347892 | 2033.724 ms |

The signed deployment grace was 2000 ms. Guest serial timestamps and the
kernel deadline use different epochs. The observed intervals are consistent
with the grace period. The receipt does not distinguish an explicit force
request from deadline expiry or establish a latency bound.

## What was checked

The exact standalone fixture ran with two normal schedulers on two
Cortex-A710 guest CPUs, 512 MiB RAM and a 64 MiB disk. Each run reached
service readiness before the replacement request. A single reason 1
dispatch reached init `<0.0.0>` and observer `<0.7.0>`. The callback
checked its supervisor was alive before entering an indefinite receive.
Neither predecessor reported a completed stop, init drain, worker joins,
C cleanup or domain abort. Both receipts identified ASID 18, generation 1
and principal `0xa4497f1c63450bbf`. The successor reused ASID 18, so the
retirement boundary separates its C cleanup from predecessor observations.

Replay rejected 17 altered traces per run, including false joins,
acknowledgement and missing successor success. The builder rejected one
scheduler, a conflicting partial boot selection and a whitespace change
to the application resource. See the [lifecycle contract](../../reference/erts-lifecycle.md#forced-retirement-during-application-shutdown)
for limits on applying this result to other services.

## Reproduction and replay

Use the [platform prerequisites](2026-12-22-erts-otp-stop.md#reproduction-and-evidence)
with a fresh output directory and the pinned OTP compiler.

```sh
mkdir -p "$OUT/ebin"
cp ports/erts/tests/stalled_stop_service.app "$OUT/ebin"
erlc +deterministic +no_debug_info +no_line_info -o "$OUT/ebin" ports/erts/tests/stalled_stop_service.erl
python3 ports/erts/build-boot-probe.py --platform-build "$PLATFORM" \
  --workload service --application-dir "$OUT/ebin" --normal-schedulers 2 \
  --stalled-stop-probe --output "$OUT/build"
python3 ports/libc/run-tests.py --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/run"
python3 ports/erts/tests/check-stop-probe.py "$OUT/run"
```

The unsigned ELF SHA-256 was
`5c98afc1176c3928db55d9091c8ae92b4f90079f3dd0da05af9b69d85a9a1e25`.
Both signed predecessors had SHA-256
`4866b7d368d27ff885668a9f7815c744c389d708da9e1d2dfa012c090574501e`.
The [evidence ledger](evidence/2026-12-23-erts-stalled-stop/SHA256SUMS)
covers the build manifest, fixture, scripts, results and serial captures.
The manifest recorded `build-runner.py` from `fb8e5813`. Both runs used
the updated `run-tests.py`. Executables, external source trees and signing
material are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-23-erts-stalled-stop
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run1"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
```
