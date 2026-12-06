# Native BEAM shared ETS and table ownership — 2026-12-06

Official BEAM now has a bounded native qualification of concurrent ETS writers,
private-table access and cleanup, heir inheritance and an explicit ownership
round trip. The signed two-normal-scheduler campaign passes **12 fixtures and
three controls**. The default one-normal-scheduler focused campaign also passes,
as do stock OTP references with both scheduler counts. This checkpoint adds
tests, a verifier and scope/evidence documentation; no runtime adaptation, native
ABI or resource policy changes were needed. M5 remains open.

## Shared state and managed lifetimes

The [service workload](../../../ports/erts/tests/ets_service.erl) is an ordinary
application/gen_server packaged through the existing service builder. During
initialization it creates one public ETS set with read and write concurrency
enabled. Two writers, bound to normal schedulers 1 and 2, each insert 1,000
distinct keys with 128-byte binary values and perform 1,000 atomic counter
updates. Each writer explicitly collects its heap ten times.

After both writers finish, the application checks every key and payload, the
atomic counter total 1001000, exact size 2001 including the counter entry, and
`ets:select_count/2` result 2000. Each writer also owns a private table containing
a 16-KiB binary. Non-owner reads reject with `badarg`; exact normal terminal
monitors precede checks that both private tables disappeared.

A third helper owns a protected table with the application server as its heir.
The server checks non-owner write rejection while the helper is live, then
observes the exact `ETS-TRANSFER`, normal owner death, new ownership and retained
data. It can write after inheritance. A fourth helper receives a separate
private table through `ets:give_away/3` and returns it through the same API.
A handshake keeps the helper in control while former-owner read and write
rejection are checked. The returned table preserves both data and exact owner.

All helper waits consume one original five-second workload deadline. A final
deadline check precedes readiness. The service's separate ten-second boot
watchdog still bounds the complete boot sequence; neither deadline restarts
between phases. There is no readiness polling or new native participant.

The server retains three live tables: shared, inherited and returned. Their
contents, the controller, code and native VM graph remain owned until forced
domain retirement. This run does not qualify generic ETS destruction, all table
types/options, allocation/GC failure cleanup or full VM shutdown.

## Native observations and independent verifier

The two-normal-scheduler run emits these ASID-28 records; timestamps are omitted:

```text
[EL0 LOG] lp=1 asid=28 [log level=INFO id=erts.smp] normal_scheduler=1
[EL0 LOG] lp=0 asid=28 [log level=INFO id=erts.smp] normal_scheduler=2
{ets_service_cleanup,writer1,<0.32.0>}
{ets_service_cleanup,writer2,<0.33.0>}
{ets_service_cleanup,heir_owner,<0.34.0>}
{ets_service_cleanup,giveaway_owner,<0.35.0>}
[log level=INFO id=erts.stdout] ets_service ready schedulers=2 rows=2000 total=1001000 gc=20 transfers=3 exits=4
{knytos_beam_service,ets_service,started}
```

The existing test-only normal-context marker supplies LP evidence; ordinary
display/log calls can execute on a dirty scheduler. This verifies the two
writers' normal scheduler placement, not simultaneous physical execution or a
scaling measurement.

The [verifier](../../../ports/erts/tests/check-ets-service.py) checks the build
manifest hash and executable identity against the execution record. It requires
four distinct managed PIDs, each with exactly one native process-local cleanup
record before its role record and readiness. These are the existing upstream
cleanup observations: the caller still owns the process and main lock there.
They are not final process-refcount, native-thread join or physical-release
receipts. Table absence and transfer assertions execute separately in Erlang.

Six corrupted-capture controls reject missing native cleanup, duplicated role,
wrong atomic total, incorrect PID correlation, missing readiness and both normal
markers on LP1. The default one-scheduler run puts both writers on scheduler 1,
calls no extra marker API and passes the other five controls. It observes the
same four helper PIDs under ASID 18, with the same ETS assertions.

The full two-scheduler campaign also qualifies its usual signature/unsupported
controls, signed zero-grace replacement, C successor and independent C survivor.
The exact retirement receipt binds ASID 28, root generation 1 and principal
`0xa4497f1c63450bbf`, with `acknowledged=false forced=true`, before descriptor
generation 2 launches the successor. The one-scheduler focused campaign passes
one fixture and its signature control, including its C successor under ASID 18.
Neither run supplies a cooperative shutdown acknowledgement.

## Stock OTP reference and reproduction

The host reference compiles the same workload with native markers disabled and
runs with `+S1` and `+S2:2`, one dirty CPU and one dirty I/O scheduler. Both return
`{ets_host_reference,pass}`. The host additionally stops the server normally and
checks that its three remaining tables disappear. That host stop is not native
shutdown qualification.

For native execution, compile with `-DKNYTOS_ERTS_NATIVE`, include the
[application resource](../../../ports/erts/tests/ets_service.app), and run:

```sh
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --normal-schedulers 2 --boot-timeout-ms 10000 \
  --application-dir /path/to/ets/ebin --output /tmp/erts-ets-build
python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-ets-build/beam-boot.elf \
  --erts-service-record 'ets_service ready schedulers=2 rows=2000 total=1001000 gc=20 transfers=3 exits=4' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --output /tmp/erts-ets-run
python3 ports/erts/tests/check-ets-service.py /tmp/erts-ets-run/result.json \
  --build-manifest /tmp/erts-ets-build/result.json
```

Omit `--normal-schedulers 2` for the default profile and change the expected
record to `schedulers=1`; add `--erts-boot-probe-only` for its focused campaign.
OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. Native campaigns
use QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, the 64-MiB development disk,
`time=call` and the trusted `erts_kernel.rs` policy. Participant capacity eight,
signed thread/stack limits, 16-MiB heap policy and 4-MiB artifact ceiling remain
unchanged.

| Unsigned artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Two normal schedulers | 4,091,424 | `30c387c4d53355ae3e8fa835776c355e205bb9fc20c0f7993d38b358c835303f` |
| One normal scheduler | 4,091,128 | `2abe08fba0382e7ee8e18f3e69499fad448eb4bc8871243498e1fc21274213e1` |

The [evidence directory](../../plans/evidence/erts-shared-ets/) retains input
compilation/reference commands and hashes, native build manifests/commands,
campaign results, checker results and lossless serial JSON line arrays with
original/normalized identities. Root-source coverage resolves consumed input
hashes; pinned upstream sources and complete binaries remain identified by the
build manifests and qualified-export ledger. Python compilation and whitespace
checks pass; OTP/Picolibc checkouts are clean. No Rust source changed.

Sustained SMP/allocator/timer pressure, broader ETS/GC failure handling, full
release boot and native orderly shutdown remain open. The earlier startup-
rollback signal-queue incident remains unresolved. These are managed ETS
transfers inside one VM; native socket inheritance remains deferred.
