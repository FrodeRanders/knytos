# Client cancellation during signed node shutdown

On 2026-12-26 two AArch64 guests completed signed node shutdown with the
OTP client cancelling an accepted native RPC while its server retained the
reply token. Both client and server retired with `acknowledged=true
forced=false` before connector shutdown. QMP recorded guest shutdown and
QEMU exited with status zero in both runs.

| Run | Agent requested shutdown (s) | Client cancellation (s) | Client retired (s) | Late reply rejected (s) | Server retired (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 12.425364 | 12.428077 | 12.481048 | 12.678456 | 12.685280 |
| 3 | 12.383926 | 12.387182 | 12.437386 | 12.635780 | 12.641428 |

These are guest serial timestamps, not latency bounds. The server used
ASID 18, principal `0xd0f17238391291e9`; the client used ASID 19,
principal `0xa4497f1c63450bbf`. Both root generations were 1.

## Fixture and observations

`--rpc-client-node-probe` selects the exact two-scheduler `stop_service`
package and adds the existing native RPC worker outside the six ERTS
records. The worker submits hold opcode 7 with case 551 and a two-byte
moved payload. The host requires both application readiness and server
acceptance before submitting one signed shutdown intent. Management health
checks precede client launch; the original management and 1000 ms call
budgets remain unchanged.

On authenticated shutdown, the server stops receiving requests and retains
its original reply token through one Rust-owned 250 ms completion timer.
This deliberate fixture pause supplies no cancellation-readiness or
completion proof. It leaves the signed shutdown deadline unchanged. The
client publishes its cancellation predicate and signals the worker queue.
The Rust adapter settles the pending call before its C completion callback
reports local interruption. Peer cancellation, timeout, ordinary replies
and wait rejection fail this profile.

In both runs the local cancellation record preceded all native joins. The
client joined its six ERTS workers and RPC worker before pollset closure,
released 1712 tracked C blocks with zero remaining, and received its exact
retirement receipt. The server then consumed the retained token through one
late reply attempt, required rejection, closed its server scope and received
its own retirement receipt. Both receipts preceded connector drain and the
agent's cooperative acknowledgement.

The late reply attempts occurred after client retirement. They do not
identify when the token first became unusable or the particular IPC error.
This covers local cancellation with a live server retaining its token,
complementing the earlier [peer-first runs](2026-12-23-erts-rpc-node.md).
Borrowed buffers, multiple calls, concurrent successful replies and forced
peer shutdown remain open. No production reply-token cancellation watch or
server drain protocol is added; see the [lifecycle contract](../../reference/erts-lifecycle.md#node-shutdown-with-an-accepted-call).

## Sandbox attempt 1

The initial invocation could not start the guest. QEMU reported:

```text
Failed to bind socket to /tmp/cabi-qmp-wnedhb_6/qmp.sock: Operation not permitted
```

No guest serial capture exists for that attempt. Its failed runner result
and QEMU diagnostic are retained under `run1`. Runs 2 and 3 allowed the
local QMP socket and forwarded management ports outside the sandbox; they
used the same OTP and server images and unchanged time budgets.

## Reproduction and evidence

Use the [platform prerequisites](2026-12-22-erts-otp-stop.md#reproduction-and-evidence),
the pinned OTP compiler, and fresh output directories. The platform export
must include the C drain API and 5000 ms clock policy.

```sh
mkdir -p "$OUT/ebin"
cp ports/erts/tests/stop_service.app "$OUT/ebin"
erlc +deterministic +no_debug_info +no_line_info -o "$OUT/ebin" ports/erts/tests/stop_service.erl
python3 ports/erts/build-boot-probe.py --platform-build "$PLATFORM" \
  --workload service --application-dir "$OUT/ebin" --normal-schedulers 2 \
  --rpc-client-node-probe --output "$OUT/build"
python3 ports/libc/run-tests.py --erts-node-shutdown --erts-boot-probe-only \
  --erts-boot-probe-elf "$OUT/build/beam-boot.elf" \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output "$OUT/run"
python3 ports/erts/tests/check-stop-probe.py "$OUT/run"
```

| Image | SHA-256 |
| --- | --- |
| Unsigned OTP | `57faad6b64e4895d359a375dbd6a7a38e71dae7bd2d182e906aded7966221de2` |
| Signed OTP | `2be3fdf929bf931d4ea3dbab63a66b149bc6d2c08ff7e907c3387bd79a443e79` |
| Signed server | `698ae4cd239dae6c3258bf6a46e05b3ab184ad84c0192e552f25ac235ec458cc` |

Replay rejects 44 altered traces per passing run, including peer cancellation,
missing or misattributed late-reply evidence, cancellation after the reply
attempt, and reply rejection after server retirement. The runner also rejects
missing node shutdown, a late-reply successor, a short node phase and conflicting
builder profiles. All 24 earlier passing shutdown captures replay with the
updated verifier.

The [ledger](evidence/2026-12-26-erts-client-node/SHA256SUMS) covers the platform
and OTP build manifests, fixture and adapter sources, runner and replay
scripts, signing/admission logs, serial records and results. Binaries and
keys are excluded. Kernel, firmware and signed service hashes are retained
in each runner result. These builds used the working-tree changes based on
`654729e5`; the archived sources identify the actual inputs.

```sh
evidence=docs/reports/milestones/evidence/2026-12-26-erts-client-node
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run3"
```
