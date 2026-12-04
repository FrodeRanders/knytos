# Experimental official BEAM execution

The opt-in boot profile executes OTP 29.1.2's actual interpreter on native
AArch64 Knytos. The default authenticated `knytos_boot_probe:run/0` computes a
recursive sum and prints `{knytos_beam_boot,500500}`. The `messages` workload
spawns an Erlang child, checks 1,000 round trips and exercises timer delivery,
cancellation and receive deadlines. The `otp` workload runs a real upstream
supervisor and gen_server with synchronous calls, casts and OTP system messages.
All three end with `erlang:halt(abort)`.
The [first execution report](../reports/milestones/2026-12-04-erts-first-beam.md)
records the signed run and preceding failures. M5 remains in progress.
The [message/timer report](../reports/milestones/2026-12-04-erts-message-timers.md)
records the subsequent live-process workload. The
[supervised-service report](../reports/milestones/2026-12-04-erts-otp-service.md)
records the first OTP service and the preceding failed attempts.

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

Add `--workload messages` to the build command to select
`knytos_message_probe`. The current build manifest must explicitly identify
`workload` as `boot`, `messages` or `otp`; missing or unknown selections reject
before campaign creation. The runner selects the corresponding fixed Erlang verdict
and records the workload in its result. The default build still produces the
original byte-identical arithmetic executable.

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

## Message and timer workload

`knytos_message_probe` uses two Erlang processes on the existing single normal
ERTS scheduler. It echoes tuples, lists and 260-byte binaries in 1,000 sequential
round trips, checks the child's count and checksum, and preserves an unrelated
mailbox message through selective receive. The child then remains alive in a
receive loop through whole-domain abort.

Timer checks cover self delivery after 25 ms, cancellation of an already-fired
timer, cancellation of a pending 60-second timer, and delivery to the child
followed by its reply. A 100 ms selective receive runs while 50 unrelated timer
messages are scheduled over one second. Acceptance requires 100–749 ms elapsed,
at least two unrelated messages retained, and some future timers still available
for cancellation. Remaining noise timers are cancelled and queued noise is
drained. The final run observed 103 ms, five unrelated messages and 45 cancelled
future timers. This finite functional bound is not a throughput benchmark.

Successful completion prints
`{knytos_beam_messages,1000,500500,timers_pass}`. The campaign records the
observed elapsed time and message/cancellation counts alongside the build and
signed-image identities. These are normal execution observations, with the
same runtime-lifetime graph and explicit abort policy as the arithmetic probe.

`erts.boot` carries structured startup records. Formatted native runtime text
uses the Knytos severity/log-ID API under `erts.runtime` because this headless
profile has no OTP logger process. Erlang's `display/1` uses the real term
formatter and common console. This is a text-diagnostic bridge; OTP logger
events with term arguments, independent files and network sinks remain open.

## Supervised OTP service

Add `--workload otp` to embed the probe, its supervisor and counter server,
plus eleven upstream support modules. Every upstream BEAM file is checked
against its Git blob from the pinned OTP checkout. `erts_internal` and
`persistent_term` come from the preloaded directory; the other nine come from
OTP's shipped bootstrap libraries. The capsule uses those actual upstream
implementations, with no replacement supervisor, gen_server or system-message
handlers. The manifest records each module's origin and digest. The larger
modules load first to reduce transient decode pressure.

This selection consistently compiles the experimental core and C entry with
upstream `SMALL_MEMORY`. It disables alloc-util allocators by default, reduces
timer preallocation and selects 12-bit timer wheels instead of 14-bit wheels.
The reviewed native argument profile still applies. This is a finite workload
within the existing 4 MiB launch heap, not a general heap-capacity solution or
a throughput claim. The other selections keep their original compiler profile.
Per-module C allocation diagnostics use `erts.boot`; their requested-byte
counters exclude allocation headers and other Rust heap users.

`knytos_otp_probe` starts a real `supervisor` with one permanent worker. It
checks `which_children`, performs 1,000 `gen_server:call` increments totalling
500500, casts an additional 10, and requires a subsequent call to return 500510.
It exercises `sys:get_state`, suspend, state access while suspended, resume and
a subsequent call. Child specification/count queries validate the live
supervision structure, and a 25 ms timer addressed to the server must produce
a reply containing the state. Success prints
`{knytos_beam_otp,1000,500510,supervision_pass}`.

The supervisor and server stay alive until explicit domain abort. No child
restart, ordinary process exit, application controller or kernel application
boot is qualified. The logger modules supply their real default-level checks;
there is no running OTP logger service or claim of OTP event-sink delivery.

## Remaining work

This profile demonstrates authenticated arithmetic, process messaging, bounded
receive/timer execution, a supervised OTP service and explicit abort. It does
not qualify full `erl_start`/OTP application boot, general module
loading or purge, live-process cleanup, managed GC failure paths, native stack
bound reporting, driver/NIF/socket/file dispatch, periodic time correction or
ordered shutdown. Unsupported memory-accounting and debugger/Unix-port paths
remain explicit terminal rejections. No Unix signal backend is introduced.

The default component-qualification export does not apply the experimental
patch. General lifecycle/cleanup qualification remains a separate M5 gate.
The next execution work is minimal OTP application startup and ordinary
process retirement/restart, followed by those interface and lifecycle gates.
Multiple-normal-scheduler workloads and sustained timer pressure remain open.
