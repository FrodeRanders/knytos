# OTP replacement deadline retention

On 2026-12-23 two AArch64 guests used the same signed OTP image to test
node shutdown during replacement. Both retained the earlier absolute
deadline. The probe recorded the reason 2 lifecycle request separately
from the minimum held by startup, so a later incoming deadline could
not pass solely because startup retained the original budget.

| Capture | Deployment grace (ms) | Original deadline (ms) | Agent deadline (ms) | Request (ms) | Runtime (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Retain | 4000 | 20995 | 22955 | 20995 | 20995 |
| Shorten | 10000 | 26887 | 22749 | 22749 | 22749 |

The deadlines use the kernel monotonic epoch. The signed phase budget
was 5000 ms in both runs. The first request kept its deadline despite a
1960 ms difference. The second deadline moved earlier by 4138 ms.

Both guests admitted generation 2 before the agent announced node shutdown
during the original application's two-second preparation callback. Each
trace showed one stop dispatch, one observer request, one deadline update
after the callback resumed, six worker joins and clean C exit. The node
receipts identified ASID 18, root generation 1 and principal
`0xa4497f1c63450bbf` with `acknowledged=true forced=false`.
Neither successor launched. Both guests drained management clients and
powered off successfully.

Replay rejected 33 altered traces per guest. The live verifier also
rejected independent substitutions of the later deadline for the incoming
request or the runtime minimum. The runner rejected retention without
node shutdown, with the ordinary idle image and with a conflicting short
phase. The [lifecycle contract](../../reference/erts-lifecycle.md#node-shutdown-during-replacement)
leaves immediate wakeup, simultaneous expiry and outstanding RPCs open.

## Reproduction and evidence

Build the [overlap fixture](2026-12-23-erts-overlap-stop.md#reproduction-and-replay)
from the current sources. The original archived image lacks the separate
request field. Run each profile in a fresh directory.

```sh
for mode in retain shorten; do
  set --
  if test "$mode" = retain; then set -- --erts-retain-deadline; fi
  python3 ports/libc/run-tests.py "$@" --erts-node-shutdown --erts-boot-probe-only \
    --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
    --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
    --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/$mode"
done
```

The unsigned ELF SHA-256 was
`9bd1a4aa375dda6543d23a390ab2b25c08e3d550cd0d7b9d6e2c2e338947384e`.
The signed ELF SHA-256 was
`be7b4da3b4de7e30fccc6536d1de42c9a867a7c0b9fab0dd7de16ffcbcb2f1cd`.
The [ledger](evidence/2026-12-23-erts-retain-deadline/SHA256SUMS)
covers the build manifest, fixture, runner, signing and admission logs,
serial captures and results. Executables and signing keys are excluded.

```sh
evidence=docs/reports/milestones/evidence/2026-12-23-erts-retain-deadline
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/retain"
python3 ports/erts/tests/check-stop-probe.py "$evidence/shorten"
```
