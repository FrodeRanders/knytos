# Native BEAM erl_init and static builtins — 2026-12-06

Native services now create their first process through upstream
`erl_first_process_otp` and execute `erl_init:start/2`. The startup initializes
three signed, statically linked builtin NIFs before entering the image-boot
adapter. The full two-normal-scheduler campaign passes **12 fixtures and three
controls**; the default one-normal-scheduler focused campaign also passes.
Each profile verifies 32 buffer/compression workers and signed forced replacement
with a C successor. M5 remains open.

## First process and permitted native providers

The service-only [patch](../../../ports/erts/otp-29.1.2-erl-init.patch) exposes a
guarded call to the existing upstream first-process constructor. That constructor
retains its real empty-parent/spawn-options path and publishes a system process
running `erl_init:start/2`, with the native boot adapter as its boot module and
an empty boot-argument list. The wrapper publishes `erts_init_process_id` before
the six system processes and schedulers start. Reentry, an uninitialized VM or
a non-startup caller rejects terminally; accepted startup state remains retained
through domain retirement.

The fixed service registry links the actual upstream `zlib`, `erl_tracer` and
`prim_buffer` providers. Typed C wrappers adapt their `ErlNifEntry *` result to
the upstream generic static-registry callback type. Common NIF initialization
populates the registry; `erl_init` then executes the ordinary builtin `on_load`
calls, including real module/code barriers and resource-type registration.
Pinned source/BEAM identities and the resulting native object hashes remain in
the build manifests. No replacement compression or buffer implementation was
introduced.

The native `erl_init` variant omits the Unix `prim_file:on_load/0` step because
the qualified signed-image backend supplies file services. Socket NIFs remain
absent. The custom boot adapter verifies its actual initial call is
`{erl_init,start,2}`, then enters the existing monitored image-backed init and
standard OTP release-script path. This advances first-process startup without
claiming full `erl_start` constructor/argument integration, Unix file APIs,
arbitrary NIFs or complete OTP compatibility.

Startup records precede the application workload:

```text
{knytos_beam_static_nifs,[zlib,erl_tracer,prim_buffer]}
{knytos_beam_erl_init,started}
```

The manifest requires `erl_init_entry: true` and exactly those three
`static_nifs`. Nonstatic module callers return `{error,{load_failed,...}}` before
the disabled dynamic-loader backend. This preserves a managed error result
without allowing external native code. The host validator also reserves the new
builtin module names against application shadowing; four counterfeit-module
controls reject without adding input modules to a host code path. All **12 host
package test groups** pass.

## Bounded native operations and cleanup

The ordinary signed
[`builtin_service`](../../../ports/erts/tests/builtin_service.erl) application
first attempts an external NIF load and requires a returned error. It then runs
32 managed workers in groups of four under one original five-second workload
deadline. Each worker owns a private `prim_buffer` term and:

- Writes 128 separate 128-byte chunks, checks size and byte search, rejects a
  negative read size without changing buffered data, and verifies copied and
  iovec reads against the complete independent input.
- Refills and wipes the buffer, compresses and uncompresses all 16 KiB through
  the real zlib NIFs, and checks an independently calculated checksum.
- Rejects a nonresource buffer argument, collects its heap and exits normally.
  The parent observes its exact result and terminal monitor before recording
  local cleanup.

Across the cohort, 524288 bytes, 32 private buffers and 32 compression round trips
are checked. Zlib's ordinary helpers close their streams through their existing
`try ... after` paths. Buffer wipe and codec close do not claim independent
destruction of every resource term or module. The common NIF module/resource-type
graph remains retained for VM lifetime. General allocation-failure handling,
shared-buffer concurrency, dirty/interrupted NIF execution, cancellation, module
unload and native VM teardown remain unqualified.

The [verifier](../../../ports/erts/tests/check-builtin-service.py) checks artifact
and manifest identities, ordered startup/workload/boot-file observations,
32 distinct managed PIDs and exactly one preceding native process-local cleanup
record per worker. In the two-scheduler profile, normal-context markers establish
scheduler 1 on LP1 and scheduler 2 on LP0. Six corrupted-capture controls reject
missing cleanup, incorrect PID correlation, duplicate worker identity, missing
static startup, missing readiness and both normal markers on LP1. The default
profile passes the other five controls without an additional marker API.

The native ready records differ only in scheduler count:

```text
builtin_service ready workers=32 bytes=524288 zip=32 buffers=32 schedulers=2
builtin_service ready workers=32 bytes=524288 zip=32 buffers=32 schedulers=1
```

The full campaign uses ASID 28 and additionally checks its C survivor. The focused
default campaign uses ASID 18. Each exact retirement receipt binds root
generation 1 and principal `0xa4497f1c63450bbf`, with
`acknowledged=false forced=true`, before descriptor generation 2 launches a
C successor. These remain forced-retirement observations, not cooperative
application stop, native joins or physical-release receipts.

## Earlier checks and reproduction

An initial focused two-scheduler library-client campaign separately verifies
the first-process/static-initializer startup and replacement before the builtin
workload was added. The first compilation attempt failed on an incorrect static
registry initializer/callback type; its commands, compiler output and original
C entry are retained as an **unexecuted** build. Typed wrappers and the actual
upstream field order corrected that compile error.

The first host workload check incorrectly expected an oversized buffer read to
preserve the input. Upstream's multi-part read can consume a prefix before
rejecting an oversized request. The failure capture is retained; the final
control uses a prevalidated negative size instead. The deadline was not enlarged.
Stock OTP references with both scheduler counts now pass the same workload.

```sh
mkdir -p /tmp/erts-builtins/ebin
erlc +deterministic +no_debug_info +no_line_info -DKNYTOS_ERTS_NATIVE \
  -o /tmp/erts-builtins/ebin ports/erts/tests/builtin_service.erl
cp ports/erts/tests/builtin_service.app /tmp/erts-builtins/ebin/
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --normal-schedulers 2 --boot-timeout-ms 10000 \
  --application-dir /tmp/erts-builtins/ebin --output /tmp/erts-builtin-build
python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-builtin-build/beam-boot.elf \
  --erts-service-record 'builtin_service ready workers=32 bytes=524288 zip=32 buffers=32 schedulers=2' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --output /tmp/erts-builtin-run
python3 ports/erts/tests/check-builtin-service.py /tmp/erts-builtin-run/result.json \
  --build-manifest /tmp/erts-builtin-build/result.json
```

Omit the scheduler option for the default profile, change the record to
`schedulers=1`, and add `--erts-boot-probe-only` for its focused run. Compile the
host reference without the native macro and run `-s builtin_service reference`.
Each output directory must be new.

| Unsigned deployment artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Initial two-scheduler library entry | 3,899,568 | `8bffc56cf1af66c13b6a7d389f657e8c23eac673117a650b656d1b695fee5bdd` |
| Final two-scheduler builtin service | 3,899,568 | `ad6d2749d007bcbe250eca8911e79576d3f4948fecd02a5cc2a9c8908d87e87f` |
| Final one-scheduler builtin service | 3,895,520 | `5ffd964716ad552c61a8c9d4fb357807e894d4e2b66a22d837eff3b21c755260` |

The [evidence directory](../../plans/evidence/erts-erl-init/) retains complete
build/command manifests, input compilation and host outputs, native campaign and
verifier results, and lossless serial JSON line arrays with original and
normalized identities. Earlier host/compiler failures remain separate. Root
source coverage resolves 1,239 consumed repository references, including earlier
startup/validator sources. Pinned upstream inputs and binaries remain identified
by build manifests and the qualified-export ledger. The SHA-256 ledger covers
every retained evidence file except itself.

OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. Native campaigns
use QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, a 64-MiB development disk,
`time=call` and the trusted `erts_kernel.rs` policy. Participant capacity eight,
signed eight-thread/64-stack-page limits, 16-MiB heap policy and 4-MiB artifact
ceiling remain unchanged. No Rust, C-runtime ABI or resource policy changed.
Python compilation, source/hash and whitespace checks pass; OTP/Picolibc
checkouts are clean. The manual was rebuilt and affected pages visually reviewed.

Full `erl_start` integration, broader NIF/library/failure/pressure qualification
and orderly native shutdown remain open. The earlier startup-rollback
signal-queue incident is unresolved; this checkpoint does not identify its cause.
Hardware-derived initial node/VM sizing remains optional follow-up.
