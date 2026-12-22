# Cooperative OTP retirement under load

On 2026-12-22 two signed replacements of the same busy application completed
without forced retirement. Both used the [idle join profile](2026-12-22-erts-native-join.md)
with the original 2000 ms deployment grace, two normal schedulers, two
Cortex-A710 guest CPUs, 512 MiB RAM and the ERTS kernel resource policy.
The additional work consisted of two supervised Erlang processes and one
pending buffer-free native timer.

| Run | Lane 1 batches | Lane 2 batches | Absolute deadline (ms) | Dispatch to retirement |
| --- | ---: | ---: | ---: | ---: |
| 1 | 17,498 | 13,617 | 19,315 | 71.593 ms |
| 2 | 15,796 | 13,182 | 19,187 | 71.496 ms |

The last column uses differences between guest serial timestamps. Their origin
differs from the kernel deadline epoch. These two observations establish no
latency bound or sustained-load guarantee.

## What was checked

Each child ran on its assigned normal scheduler and announced its PID after
16 batches. At shutdown each processed one last queued batch after receiving
its drain message. The application matched the reply reference, PID and
lane. The verifier checked the original PID, consecutive batch numbers and
the sum of the integers 1 through 256 multiplied by lane and batch count.
Both children stopped in reverse startup order before the application stop
callback. The records cover work submitted by this fixture. They do not
measure utilization or establish admission closure for external clients.

The startup poller retained a 60-second timer through both application
shutdown and all six exact native joins. It then closed the source through
the Rust pollset owner before expiration, checked the stale selector and
closed the pollset. The [lifecycle contract](../../reference/erts-lifecycle.md#cooperative-retirement-under-load)
describes the cancellation checks. C cleanup released 1713 tracked blocks
with zero remaining. Both supervisor receipts identified ASID 18, generation
1, principal `0xa4497f1c63450bbf`, acknowledged true and forced false.
The C successor reused ASID 18 after the receipt.

Both passing captures rejected 31 mutations each. These included missing
stages, an incorrect child PID, a replayed batch count, an incorrect sum,
a duplicate lane and premature timer cancellation. The builder rejected a
one-scheduler selection, conflicting join profiles and a same-name resource
with an extra whitespace line. Outstanding RPCs with borrowed buffers,
partial boot, unresponsive callbacks, deadline expiry and node shutdown
remain separate qualification targets.

## Reproduction and replay

Use the [platform prerequisites](2026-12-22-erts-otp-stop.md#reproduction-and-evidence)
with a fresh output directory and the pinned OTP compiler.

```sh
mkdir -p "$OUT/ebin"
cp ports/erts/tests/busy_stop_service.app "$OUT/ebin"
erlc +deterministic +no_debug_info +no_line_info -o "$OUT/ebin" ports/erts/tests/busy_stop_service.erl
python3 ports/erts/build-boot-probe.py --platform-build "$PLATFORM" \
  --workload service --application-dir "$OUT/ebin" --normal-schedulers 2 \
  --busy-join-probe --output "$OUT/build"
python3 ports/libc/run-tests.py --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/run"
python3 ports/erts/tests/check-stop-probe.py "$OUT/run"
```

The unsigned image SHA-256 was
`7947bafe427a9a69e102da0ddc67bb9cad74d4186015e503fc099e24efde2ab7`.
Both signed predecessors had SHA-256
`f6fe8a71629d1f620a4a1bbe9c68a806ac58289216231ef12f3f6a6541a024d1`.
The [evidence ledger](evidence/2026-12-22-erts-busy-stop/SHA256SUMS)
covers the build manifest, fixture and adapter sources, both serial captures
and results, and verifier scripts. The build recorded the previous runner
before the busy checks were added. Its copy matches that manifest hash.
Both native runs used the archived updated runner. Executables, external
source trees and signing material are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-22-erts-busy-stop
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run1"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
```
