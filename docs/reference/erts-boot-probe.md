# Experimental official BEAM execution

The opt-in boot profile executes OTP 29.1.2's actual interpreter on native
AArch64 Knytos. The authenticated `knytos_boot_probe:run/0` computes a recursive
sum and prints `{knytos_beam_boot,500500}`, then calls `erlang:halt(abort)`.
The [first execution report](../reports/milestones/2026-12-04-erts-first-beam.md)
records the signed run and preceding failures. M5 remains in progress.

## Build and run

Start with the configured, qualified native math export produced by the
[math BIF workflow](../plans/erlang-m5-math-bifs.md). Its archive, SDK and
configured-source identities are checked before copying it. The original
export is never patched or rebuilt in place.

```sh
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-erts-export \
  --output /tmp/erts-boot-build --erlc /path/to/otp29/erlc

python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-boot-build/beam-boot.elf \
  --picolibc-source /path/to/picolibc --smp 2 \
  --disk-size-mib 64 \
  --resource-policy "$PWD/crates/catten/src/resource_policy/deployment_campaign_256.rs" \
  --output /tmp/erts-boot-run
```

Use a fresh output directory for each build or campaign. Development iterations
may add `--erts-boot-probe-only`, which omits the ordinary C controls and retains
signature acceptance/tamper rejection. The normal campaign includes the C
controls and survivor. The runner verifies the unsigned ELF against its adjacent
build manifest, then signs and deploys it through the ordinary scoped launcher.
An Erlang verdict alone is insufficient: the expected ERTS abort diagnostic and
kernel abort of that exact launched ASID must also appear.

The builder records commands, source/object/archive hashes, module/compiler
identities and the final link map. It rebuilds all selected providers with
`ERTS_KNYTOS_BOOT_PROBE`, including callers that inline heap-factory code.
Bundled zlib, PCRE and Ryu are target builds. Socket/terminal NIFs and Unix crash
dump code are excluded. There are no substitute interpreter or BIF providers.

## Execution and ownership

The experimental entry composes the existing constructor chain, initializes
the real opcode/BIF table and term formatter, loads the actual pinned `erlang`
preload followed by the probe, and commits the real code index. The `erlang`
preload activates BIF export stubs. Its bytes must match OTP's pinned Git blob
`f5fd07888d8a38969331f462a5a355301b600b59`. Both modules are embedded in read-only
ELF storage covered by the executable signature; no external module reader or
unauthenticated code search is added.

The first process uses `erl_create_process` with upstream's empty-parent
bootstrap contract. Actual scheduler records, run queues, thread-progress
registration and interpreter entry execute. The six participants are startup,
normal scheduler, dirty CPU scheduler, dirty I/O scheduler, auxiliary worker
and system-message dispatcher. Startup becomes the real managed poll
participant and retains the sole CQ-zero reader. Native workers use the SDK's
admitted default stacks. A managed poll wait uses real prepare/finalize-wait
transitions; admission rejection is terminal rather than an outer-loop retry.

The complete VM graph and native roster have runtime lifetime. The experiment
ends by explicit whole-domain abort, without attempting C graph teardown or
claiming scheduler joins. Unexpected Erlang process exit is diagnosed and
rejected at entry to ordinary exit cleanup. No snapshot, printed result or
thread-progress value authorizes stack, literal, NIF or physical reclamation.
The existing C16/C18 owner families still apply.

`erts.boot` carries structured startup records. Formatted native runtime text
uses the Knytos severity/log-ID API under `erts.runtime` because this headless
profile has no OTP logger process. Erlang's `display/1` uses the real term
formatter and common console. This is a text-diagnostic bridge; OTP logger
events with term arguments, independent files and network sinks remain open.

## Remaining work

This profile demonstrates one authenticated Erlang computation and explicit
abort. It does not qualify full `erl_start`/OTP application boot, general module
loading or purge, live-process cleanup, managed GC failure paths, native stack
bound reporting, driver/NIF/socket/file dispatch, periodic time correction or
ordered shutdown. Unsupported memory-accounting and debugger/Unix-port paths
remain explicit terminal rejections. No Unix signal backend is introduced.

The default component-qualification export does not apply the experimental
patch. General lifecycle/cleanup qualification remains a separate M5 gate.
The next execution work is a bounded Erlang message/timer workload and minimal
OTP startup, followed by those interface and lifecycle gates.
