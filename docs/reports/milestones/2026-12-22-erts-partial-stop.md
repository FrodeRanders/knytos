# Signed replacement during OTP application startup

On 2026-12-22 both signed replacements reached the original OTP init while
`partial_stop_service:start/2` was blocked. The predecessor aborted before
service readiness. The supervisor recorded `acknowledged=false forced=false`
before launching the successor. This qualifies the terminal abort path at
one boot phase. It provides no evidence of orderly cleanup or worker joins.

The fixture used two normal schedulers on two Cortex-A710 guest CPUs,
512 MiB RAM, a 64 MiB disk and the ERTS kernel resource policy. The original
five-second boot watchdog remained armed. The deployment grace was 2000 ms.

| Run | Startup marker (s) | Dispatch (s) | Absolute deadline (ms) | Retirement (s) | Dispatch to retirement |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 10.912340 | 11.321304 | 18955 | 11.348642 | 27.338 ms |
| 2 | 10.871042 | 11.297156 | 18910 | 11.328254 | 31.098 ms |

Intervals use guest serial timestamps. The kernel deadline has a different
epoch. These observations establish no latency bound.

## What was checked

The application callback `<0.37.0>` identified init `<0.0.0>` and waited
indefinitely. Its startup marker triggered replacement. Observer `<0.7.0>`
dispatched one authenticated request with reason 1. Init identified boot
worker `<0.10.0>` before halting with `code=-2 flush=0 initialized=1`.
The C abort and kernel address-space abort preceded the retirement receipt
for ASID 18, root generation 1 and principal `0xa4497f1c63450bbf`.
The generation 2 C successor reused ASID 18 and passed case 0 with exit 0
and zero remaining blocks. That block count belongs only to the successor.

Replay rejected 19 altered traces per run, including false readiness,
worker joins, acknowledgement and forced retirement. The builder rejected
a single scheduler, conflicting busy and partial probes, and a whitespace
change to the application resource. Earlier startup phases, outstanding
RPCs, deadline expiry and whole-node shutdown remain open. This control
does not resolve the separate startup rollback incident.

## Reproduction and replay

Use the [platform prerequisites](2026-12-22-erts-otp-stop.md#reproduction-and-evidence)
with a fresh output directory and the pinned OTP compiler.

```sh
mkdir -p "$OUT/ebin"
cp ports/erts/tests/partial_stop_service.app "$OUT/ebin"
erlc +deterministic +no_debug_info +no_line_info -o "$OUT/ebin" ports/erts/tests/partial_stop_service.erl
python3 ports/erts/build-boot-probe.py --platform-build "$PLATFORM" \
  --workload service --application-dir "$OUT/ebin" --normal-schedulers 2 \
  --partial-boot-probe --output "$OUT/build"
python3 ports/libc/run-tests.py --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/run"
python3 ports/erts/tests/check-stop-probe.py "$OUT/run"
```

The unsigned ELF SHA-256 was
`6b5b6122806d27719cbecedd9e0441bc44ea109a93ec343e376a6e94a74be831`.
Both signed predecessors had SHA-256
`797e79070b1975d8c5caf8e21dbeffffdd8d461f54580210935ad30020bcde37`.
The [evidence ledger](evidence/2026-12-22-erts-partial-stop/SHA256SUMS)
covers the build manifest, fixture, init patch, scripts, results and serial
captures. The manifest recorded `build-runner.py` from commit `6a83084c`.
Run 1 used `run1-runner.py`. Run 2 used `run-tests.py` with stricter
duplicate marker and ASID checks. Both captures passed the stricter replay.
Executables, external source trees and signing material are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-22-erts-partial-stop
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run1"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
```
