# Native BEAM init as first system process — 2026-12-06

Registered `init` is now the actual first system process of the native service,
entered through upstream `erl_first_process_otp` and `erl_init:start/2`. A separate
linked observer supervises startup. The full two-normal-scheduler campaign
passes **12 fixtures and three controls**; the default one-normal-scheduler
focused campaign also passes. Both correlate native and managed init identity,
complete 32 builtin-resource workers and qualify signed forced replacement.
M5 remains in progress.

## First-process identity and startup ownership

The [native entry patch](../../../ports/erts/otp-29.1.2-erl-init.patch) now calls
the upstream first-process constructor with boot module `init` and eleven fixed
arguments selecting minimal mode and the signed `/capsule` release image.
The constructor copies those arguments into Erlang binaries on its unpublished
empty-parent heap. Its ordinary system-process construction publishes
`erts_init_process_id` before the six managed system processes and schedulers
start. No custom controller precedes registered init.

Real `erl_init:start/2` retains the three permitted builtin on-load calls, then
calls native `init:boot/1`. The service-only
[image patch](../../../ports/erts/otp-29.1.2-image-boot.patch) captures one original
monotonic deadline before spawning the linked observer and constructing the
immutable file map. Init registers itself, reports its PID to the observer and
waits for the observer's ready handshake. That observer prepares its watchdog,
monitors the exact init PID, checks `whereis(init)` and its
`{erl_init,start,2}` initial call, then releases init to continue boot.
The handshake records observer preparation; it does not prove native timer
registration, completion or quiescence. It does not restart the deadline.

The observer releases init **before** its synchronous startup subscription,
allowing init to enter its receive loop and answer. Pending and already-started
subscription results both work. Existing script identity, running application,
master, callback-path, deadline and watchdog-exit checks precede readiness.
Afterward the observer blocks on exact init/application-master termination
monitors. The complete VM graph remains retained through domain retirement.
The service-only `init:boot_image/3` entry and custom first-process `boot/1`
controller were removed. The separate embedded-script component probes retain
their existing entry; a service boot-file failure cannot select that fallback.

Both native profiles observe:

```text
[log level=INFO id=erts.boot] BEAM first process pid=<0.0.0> module=init
{knytos_beam_static_nifs,[zlib,erl_tracer,prim_buffer]}
{knytos_beam_init_root,<0.0.0>,<0.7.0>}
{knytos_beam_erl_init,started}
```

The manifest requires `init_is_first_process: true`, alongside the existing
explicit entry/static-provider fields. The runner requires exactly one native
first-process observation and one managed root observation, matching init PIDs
and a distinct observer PID. Numeric PIDs are observations, not hardcoded
acceptance values. Service results retain those identities. The
[builtin verifier](../../../ports/erts/tests/check-builtin-service.py) also checks
phase ordering, 32 distinct worker results and their preceding native local
cleanup records, plus the two-profile LP1/LP0 normal-scheduler markers.
Three new corrupted-capture controls reject wrong first-process identity, an
observer identical to init and missing managed init identity. Together with the
existing controls, nine reject in the two-scheduler profile and eight in the
default profile.

## Native results and limits

The unchanged signed builtin workload checks 524288 bytes, 32 private buffers,
32 compression round trips and exact worker monitor/cleanup correlation.
The full campaign runs the service as ASID 28; the focused default campaign uses
ASID 18. Both exact retirement receipts bind root generation 1 and principal
`0xa4497f1c63450bbf`, with `acknowledged=false forced=true`, before descriptor
generation 2 launches a successful C successor. The full campaign also checks
an independent C survivor. This qualifies forced domain replacement, without
claiming cooperative application stop, native worker joins or physical release.

An earlier campaign attempt failed before guest execution because the sandbox
denied QEMU's local QMP socket. Its failed result and exact QEMU diagnostic are
preserved separately. The permitted repeat used a new output directory; no
native failure is attributed to the unstarted guest.

A separate one-millisecond startup-budget control reaches the same init/observer
identity handshake, then reports `{knytos_beam_service_failed,boot_timeout}`,
terminal exit and domain abort. No workload-ready or service-ready record and no
generation-2 successor occur. The ordinary success runner correctly records
`failed` (`service aborted before ready`); a separate evidence check accepts only
those bounded-failure observations. Its deadline was chosen before the run and
was not extended. This supplies no cleanup acknowledgement or rollback proof.

| Unsigned deployment artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Two-normal-scheduler builtin service | 3,899,568 | `7b28b8fe16196e5578564c37470aa81f173791299c1cf7e4b5165010858140ee` |
| Default one-normal-scheduler builtin service | 3,895,520 | `872da837265ac6a6102a338186c7e7f5a034cdc3c4e61129745bf8c22986baf7` |
| One-millisecond startup control | 3,895,520 | `4d3d3744c75a5fe1bc59c4f41b46d50a8d7b3c77b22d6246387be487e4933d71` |

Diagnostic and stripped ELFs have identical PT_LOAD tuples and payload bytes.
The current native profile still uses the staged C constructor sequence, fixed
one/two-normal-scheduler cohorts, signed eight-thread/64-stack-page limits,
16-MiB heap policy and 4-MiB deployment-artifact ceiling. The Unix file/socket
NIFs and external native libraries remain unavailable. This checkpoint makes
init the actual upstream first process; it does not select full `erl_start` or
qualify arbitrary OTP libraries, module replacement or orderly VM shutdown.
The earlier startup-rollback signal-queue incident remains unresolved; these
passing runs do not establish its cause. Hardware-derived initial node/VM sizing
remains optional follow-up.

## Reproduction and evidence

Use the existing builtin workload and qualified immutable platform export:

```sh
mkdir -p /tmp/erts-init-root-input/ebin
erlc +deterministic +no_debug_info +no_line_info -DKNYTOS_ERTS_NATIVE \
  -o /tmp/erts-init-root-input/ebin ports/erts/tests/builtin_service.erl
cp ports/erts/tests/builtin_service.app /tmp/erts-init-root-input/ebin/
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --normal-schedulers 2 --boot-timeout-ms 10000 \
  --application-dir /tmp/erts-init-root-input/ebin --output /tmp/erts-init-root-build
python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-init-root-build/beam-boot.elf \
  --erts-service-record 'builtin_service ready workers=32 bytes=524288 zip=32 buffers=32 schedulers=2' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --output /tmp/erts-init-root-run
python3 ports/erts/tests/check-builtin-service.py /tmp/erts-init-root-run/result.json \
  --build-manifest /tmp/erts-init-root-build/result.json
```

Omit the scheduler option for the default profile, change its expected record to
`schedulers=1`, and add `--erts-boot-probe-only` for a focused run. Each output
directory must be new. To reproduce the timeout control, build the default
profile with `--boot-timeout-ms 1` and run the focused campaign without a
workload-ready expectation; expect its ordinary success verdict to fail.
OTP remains pinned to
`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`; native campaigns use QEMU 11.1.3,
two Cortex-A710 vCPUs, 512 MiB RAM, a 64-MiB development disk, `time=call` and
the trusted `erts_kernel.rs` policy.

The [evidence directory](../../plans/evidence/erts-init-root/) retains complete
build/command manifests, input compilation, host package results, native campaign
and checker results, and lossless serial JSON line arrays with original and
normalized identities. The sandbox failure and intentional timeout remain separate. Source coverage
resolves 1,380 consumed repository references, and the SHA-256 ledger covers every retained
evidence file except itself. All twelve host package test groups, Python syntax
and whitespace checks pass. No Rust, C-runtime ABI or resource policy changed.
The manual was rebuilt and affected pages visually reviewed.
