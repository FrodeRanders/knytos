# Active RPC during signed node shutdown

On 2026-12-23 two AArch64 guests completed signed node shutdown with one
accepted RPC awaiting a reply. In both runs the hold server dropped its
reply token first. The client worker observed the scalar IPC cancellation
result before startup dispatched reason 2. Both domains retired with
`acknowledged=true forced=false` before connector shutdown.

| Run | Server accepted (s) | Agent requested shutdown (s) | Peer cancellation (s) | Server retired (s) | OTP retired (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 11.899853 | 12.449546 | 12.451220 | 12.461433 | 12.505154 |
| 3 | 11.846672 | 12.354190 | 12.355960 | 12.366136 | 12.411204 |

Guest serial timestamps establish the observed ordering. These runs
provide no latency bound. The server used ASID 18 and principal
`0xd0f17238391291e9`. The client used ASID 19 and principal
`0xa4497f1c63450bbf`. Both root generations were 1.

## Failed run 1

The original runner performed both TLS health checks after application
readiness. The server accepted at 11.331136 s. At 12.325926 s the worker
failed its local cancellation assertion and the client aborted at
12.326982 s. The agent announced shutdown at 12.352116 s. The host
rejected the missing client dispatch despite a successful power-off.
The assertion occurred about one second after submission, consistent
with the call budget. Its exact status was not recorded, so the trace
cannot establish a timeout as the cause.

Runs 2 and 3 moved the two health checks ahead of client launch. The
management deadline still starts before those checks and covers the
entire operation. The same signed images, 1000 ms call budget, four
held management peers and single shutdown submission were used. This
changes test sequencing and leaves slow admission as a potential failure.

## Coverage

The fixture requires readiness and server acceptance before shutdown.
The Rust worker settled the moved-payload call. Startup joined all six
ERTS workers and the RPC worker before pollset closure and clean C exit.
The agent retired cooperatively, both management ingress services drained
their clients and QMP recorded guest shutdown with QEMU exit status zero.

Replay rejected 36 altered traces per passing run. The runner rejected
missing node shutdown, a late-reply successor and a conflicting short
phase. All eight management observation tests passed, including a check
that expired preparation cannot submit a mutation. Client-first cancellation
during node shutdown remains unobserved. See the [lifecycle contract](../../reference/erts-lifecycle.md#node-shutdown-with-an-accepted-call)
for the distinction between local interruption and peer cancellation.

## Reproduction and evidence

Use the [platform prerequisites](2026-12-22-erts-otp-stop.md#reproduction-and-evidence)
and pinned OTP compiler with a fresh output directory.

```sh
mkdir -p "$OUT/ebin"
cp ports/erts/tests/stop_service.app "$OUT/ebin"
erlc +deterministic +no_debug_info +no_line_info -o "$OUT/ebin" ports/erts/tests/stop_service.erl
python3 ports/erts/build-boot-probe.py --platform-build "$PLATFORM" \
  --workload service --application-dir "$OUT/ebin" --normal-schedulers 2 \
  --rpc-node-probe --output "$OUT/build"
python3 ports/libc/run-tests.py --erts-node-shutdown --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/run"
python3 ports/erts/tests/check-stop-probe.py "$OUT/run"
```

| Image | SHA-256 |
| --- | --- |
| Unsigned OTP | `f884413b7870b2867c4ad69d2b97c19372cd7d43045fff187efc00a8a3af1fc5` |
| Signed OTP | `4fc7f14379eab8151bc4efd2d16718fe8b558a22c8dc17dbb634bff7f14676d9` |
| Signed server | `c54cd9f88f2f782158ad22cbf60543b628eb0841d9488490c0959c5acb387266` |

The [ledger](evidence/2026-12-23-erts-rpc-node/SHA256SUMS) covers the build
manifest, fixture and adapter sources, scripts, signing and admission logs,
serial captures and results. The build recorded the runner from `41576e74`.
The original failed runner and drain helper are archived separately.
Executables and keys are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-23-erts-rpc-node
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run3"
```
