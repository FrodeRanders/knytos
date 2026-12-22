# Native OTP application stop during signed replacement

On 2026-12-22 two runs of the same signed AArch64 service reached the end
of OTP application shutdown. **Native retirement was forced in both runs.**
No worker joins or cooperative ERTS acknowledgement were attempted.
The [lifecycle contract](../../reference/erts-lifecycle.md) describes the
remaining gates and the trust limits of this fixture.

## Observations

The fixture uses OTP 29.1.2 at
`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, two normal schedulers, two
Cortex-A710 guest CPUs, 512 MiB RAM, a 64 MiB disk, the ERTS kernel policy,
a 5000 ms clock sample age limit and a 2000 ms signed retirement grace.
All three deployments used ASID 18, root generation 1 and principal
`0xa4497f1c63450bbf`. The generation-2 successor reused the ASID. The exact
retirement receipt separates the two lifetimes.

| Run | Kernel deadline (ms) | Dispatch to init marker (serial time) | Receipt |
| --- | ---: | ---: | --- |
| 1 | 18914 | Marker absent | Aborted, neither forced nor acknowledged |
| 2 | 18920 | 37.852 ms | Forced, unacknowledged |
| 3 | 18975 | 38.908 ms | Forced, unacknowledged |

Intervals are differences between log timestamps. They are neither deadline
comparisons nor a latency guarantee. The first run reached the application
stop callback, then logged `[erts] rwmutex operation failed` and aborted.
The profile omitted the port table initialization normally supplied by
`erts_init_io`. OTP calls `erlang:ports/0` during shutdown, which uses that
table's list lock. The failing log has no lock identity or stack trace, so
the exact failing acquisition remains unconfirmed. Build 2 initialized the
real empty index and added a direct empty port enumeration in the callback.
It installs no Unix drivers.

In runs 2 and 3 the reactor observed reason 1, dispatched once to the first
process and continued bounded pollset waits. The original observer
`<0.7.0>` requested stop through `init:stop()` for init `<0.0.0>`.
The service ran `prep_stop` with its supervisor alive, the linked child
observed shutdown, and `stop` verified supervisor death and an empty port
list. Init reached the probe fence after `clear_system` and `stop_heart`.
A process release log followed that marker in run 2. The marker cannot
establish native quiescence. Each successor passed the C fixture.

## Reproduction and evidence

From the repository root, set PLATFORM to a fresh qualified native math-BIF
export with the C drain API and 5000 ms clock policy. Set OUT to a fresh
working directory. Use the pinned OTP compiler and picolibc checkout.

```sh
mkdir -p "$OUT/ebin"
cp ports/erts/tests/stop_service.app "$OUT/ebin"
erlc +deterministic +no_debug_info +no_line_info -o "$OUT/ebin" ports/erts/tests/stop_service.erl
python3 ports/erts/build-boot-probe.py --platform-build "$PLATFORM" \
  --workload service --application-dir "$OUT/ebin" --normal-schedulers 2 \
  --stop-probe --output "$OUT/build"
python3 ports/libc/run-tests.py --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/run"
python3 ports/erts/tests/check-stop-probe.py "$OUT/run"
```

The [evidence ledger](evidence/2026-12-22-erts-otp-stop/SHA256SUMS)
covers raw serial records, runner results, both build manifests, the failed
source variants and verifier sources. The signed predecessor SHA-256 was
`9cfadb254b49a2f4c9e0888d9be91cfeedafb2d3ec099bcc39b14b6c4faaea59`
in run 1 and
`cdfc33e5973f703c2ffb9ecf02f5a3a373d5654cfb5fadd17e52d605a7a6bf13`
in runs 2 and 3. Executables, external trees and signing material are
excluded. Replay verifies the captured order and rejects ten mutations per
passing capture. It does not execute the guest.

```sh
evidence=docs/reports/milestones/evidence/2026-12-22-erts-otp-stop
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run3"
```
