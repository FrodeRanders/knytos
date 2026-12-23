# Accepted native RPC during OTP replacement

On 2026-12-23 two signed replacements of the same two-scheduler OTP
service passed with one accepted call awaiting a reply. The server
reported receipt of a payload before replacement. The client cancelled
the call and joined its service worker before pollset closure. Both
supervisor receipts recorded `acknowledged=true forced=false`.

| Run | Server acceptance (s) | Cancellation request (s) | Cancelled result (s) | Service worker join (s) | Retirement (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 11.294702 | 11.797937 | 11.800345 | 11.842793 | 11.856577 |
| 2 | 11.434820 | 11.899115 | 11.902141 | 11.946434 | 11.957850 |

Times are guest serial observations. They establish event ordering
without a latency guarantee. The service worker's call budget was 1000 ms
and the signed replacement grace was 2000 ms.

## Scope and evidence

The signed hold server ran in ASID 18 with principal `0xd0f17238391291e9`.
The native client in ASID 19 submitted opcode 1 with case 551 and two
bytes copied into a moved page. The server retained the reply token and
dropped the incoming memory after the handler returned. The host required
both server acceptance and normal OTP application readiness before
submitting generation 2.

Startup published cancellation and signalled the worker's private queue.
The worker required the cancelled status from the Rust adapter. Startup
joined the six ERTS workers and then joined the service worker in slot 7.
Both predecessors released 1712 tracked C blocks with zero remaining.
The supervisor retired root generation 1 for principal `0xa4497f1c63450bbf`
before the generation 2 C successor reused ASID 19 and passed case 0.

The [lifecycle contract](../../reference/erts-lifecycle.md#replacement-with-an-accepted-native-call)
describes the ownership boundary. This test exercises the native worker
alongside OTP. It does not test a borrowed page, a late reply attempt,
physical reclamation, or an Erlang-facing RPC interface.

Replay rejected 30 altered traces per run, including missing and duplicate
acceptance, server retirement, reversed cancellation and join order, and
premature pollset closure. The builder rejected a conflicting busy profile
and the runner rejected node shutdown with this replacement fixture.

## Reproduction and replay

Use the [platform prerequisites](2026-12-22-erts-otp-stop.md#reproduction-and-evidence)
with a fresh output directory and pinned OTP compiler.

```sh
mkdir -p "$OUT/ebin"
cp ports/erts/tests/stop_service.app "$OUT/ebin"
erlc +deterministic +no_debug_info +no_line_info -o "$OUT/ebin" ports/erts/tests/stop_service.erl
python3 ports/erts/build-boot-probe.py --platform-build "$PLATFORM" \
  --workload service --application-dir "$OUT/ebin" --normal-schedulers 2 \
  --rpc-stop-probe --output "$OUT/build"
python3 ports/libc/run-tests.py --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/run"
python3 ports/erts/tests/check-stop-probe.py "$OUT/run"
```

| Image | SHA-256 |
| --- | --- |
| Unsigned OTP | `cf646692effed537b5dc9cfa72b4aeba5ed623381e0cc0dff6968df12454b132` |
| Signed OTP | `0c8a1aae39d2273864bff17ffb4b2c59aae6d243fae8adc09e44d022239d516b` |
| Signed hold service | `c54cd9f88f2f782158ad22cbf60543b628eb0841d9488490c0959c5acb387266` |

The [ledger](evidence/2026-12-23-erts-rpc-stop/SHA256SUMS) covers the
manifest, fixture and adapter sources, runner versions, signing and
admission logs, serial captures and results. The build recorded the
runner from `4efc7f93`. Run 1 used `run1-runner.py`. Run 2 used
`run-tests.py` with additional server checks and omitted an unused
server replacement descriptor. Both passed the stricter replay.
Executables and signing keys are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-23-erts-rpc-stop
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run1"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
```
