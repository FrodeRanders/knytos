# Native ERTS common millisecond sleep

Observed 2026-11-28 on `feature/erlang-runtime`, based on
`319e4d99` plus the inputs in the
[manifest](../../plans/evidence/erts-native-sleep/summary.json).

The explicit native-sleep mode removes POSIX `select` from the selected common
`erts_milli_sleep` implementation. Both actual internal archives build and link
through upstream Make rules. This qualifies one native utility prerequisite,
not complete emulator startup or the full-runtime callers of that utility.

The final combined campaign passes **41 fixtures and three controls** in one
fresh guest. Both archive variants and all five terminal fault fixtures pass,
as do fifteen host boundary/fault cases and the profile/mode rejection controls.
The [configure result](../../plans/evidence/erts-native-sleep/configure-result.json),
[guest result](../../plans/evidence/erts-native-sleep/guest-result.json) and
[serial capture](../../plans/evidence/erts-native-sleep/serial.txt) retain their
identities and observations. All 68 final stored payload hashes verify, with
disjoint allocations and an exact reachable bitmap; see the
[disk inspection](../../plans/evidence/erts-native-sleep/disk-inspection.json).

## Reproduce

Use OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Output directories must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --clock-sample-age-ms 5000 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output /fresh/native-sleep
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/native-sleep --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output /fresh/native-sleep-guest
```

There is no case filtering, enlarged disk or relaxed wait deadline. The previous
[extent-selection correction](../investigations/2026-11-28-object-store-extent-selection.md)
is part of the base and permits a combined campaign. Earlier failed storage
captures remain separate.

## Deadline and terminal policy

Nonpositive durations retain the upstream zero-return no-op without clock
reads or waits. Positive durations prepare one checked unsigned nanosecond
deadline. Each private-CQ wait rounds its remaining fractional millisecond
upward and is capped at `UINT32_MAX` milliseconds. After either a ready hint or
a deadline result, the helper rereads the clock and retains the original
deadline. It creates no completion capability, event, heap allocation or global
owner, and consumes no reactor CQ-zero entry.

Clock failure/reversal, unrepresentable arithmetic, rejected waiting, shutdown
and unexpected statuses emit a bounded literal and abort. A failed diagnostic
still aborts. Existing ERTS callers sometimes loop on nonzero sleep results;
the initial native policy terminates these failures rather than permitting a
retry loop over rejected waits. Successful return zero means the requested
delay elapsed or the duration was nonpositive. No formatter, finalizers or
resource teardown enters this failure path.

The common source patch is confined to `ERTS_KNYTOS`. A staged helper header
contains the implementation. Native-macro removal preserves the pinned
nonnative source lines, including string-literal whitespace. Common sleep
references link using the pinned declaration and real internal archives, with
no replacement ERTS symbols. Their only remaining optional undefined import
is the SDK's previously qualified weak `getentropy` probe. Descriptor formatting
still rejects linkage. Omitting the new option retains the earlier unsupported
sleep control, and selecting it without native console rejects before staging.

## Verification scope

Fifteen host cases exercise the same staged helper under UBSan with an
independent clock/wait implementation. They cover no-ops, millisecond rounding,
unrelated ready and early deadline hints, long-wait chunks, the final
representable deadline, multiplication/addition overflow, initial/subsequent
clock failure, reversal, rejected waiting, shutdown, unexpected status and failed
diagnostics. Fault tests assert exact clock/wait counts before terminal exit;
the helper must not replay a rejected wait. A missing-private-worker-profile
compile control also rejects.

Signed fixtures use the real common function from both archives on startup
and a registered C SDK worker. The worker deliberately signals startup's
private CQ while both execute timer delays. Startup must complete its original
thirty-millisecond delay despite those hints, then stop and join the exact
worker before destroying its fixture event. Both participants check elapsed
time through real kernel monotonic reads. Link-only wrappers inject waiter
rejection, overflow, clock failure, shutdown and failed diagnostics in separate
domains. Their abort observer checks no replay and zero remaining C allocations
before delegating to the real domain abort. Production archives contain no
fault hooks.

Timer delay provides no resource readiness, cleanup confirmation or continuous
ERTS clock refresh. Reactor use delays that reactor's application work. These
fixtures do not establish IRQ/signal safety, arbitrary enclosing-lock safety,
physical domain retirement, restart recovery or the behavior of every complete
emulator call site. CPU discovery/topology, later allocator/lock initialization,
descriptor I/O, capacity, refresh ownership, dependency closure and matching
host bootstrap remain M5 work.

| Artifact | SHA-256 |
| --- | --- |
| Regular/reentrant internal archives, each | `7f8624798949851cfad9a25b542bc4167f433bdcf93da7a101f53837087e2d30` |
| Unchanged common CPU archive | `f13be76e085511b8a8533b07d9939986ed84835f1538bba89acdab3d9d4fcac9` |
| Guest kernel | `80ff0023449938bfb215b8c5de387cb7968ea496b3d4157ecedd0799a4e829b9` |
| Guest boot image | `dea956cdf0fc53e03bb99f50b10b8789b7f9177385137bbd7a88f693afbfbf93` |
| Final data disk | `39b967fa0d49b3dc8834d6e20a8f93503260429b06e4ffb43938acab943d7e46` |

The guest result retains firmware/QEMU and signed image identities; the
manifest records source and evidence hashes. Executables and full disk images
remain unversioned. Metadata, relevant diagnostics and payload identities are
retained above. Python compilation and workspace formatting checks pass. The
required signed AArch64 service build is part of the campaign's baseline build.
