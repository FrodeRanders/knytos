# Official BEAM supervised OTP service — 2026-12-04

The signed native BEAM capsule now runs an upstream OTP `supervisor` and
`gen_server` on AArch64 Knytos. The counter worker handles 1,000 synchronous
increments, a cast, state queries, OTP system messages and a timer reply.
The full two-vCPU QEMU campaign passes **12 fixtures and three negative
controls**, including a C survivor after BEAM's explicit domain abort.
M5 remains in progress: this is direct authenticated module execution, without
the application controller, full kernel application boot or orderly shutdown.

The final capture contains:

```text
{beam_otp_phase,start}
{beam_otp_phase,supervisor_init}
{beam_otp_phase,server_init}
{beam_otp_phase,supervisor_started}
{beam_otp_phase,calls_pass}
{beam_otp_phase,system_messages_pass}
{knytos_beam_otp,1000,500510,supervision_pass}
[erts] terminal exit code=-2 flush=0 initialized=1 message=
[log level=ERROR id=c.runtime] [c-runtime] abort
Aborting user address space 28
```

These observations belong to launched BEAM ASID 28. The survivor runs as ASID
29 and exits with zero remaining C allocations. The
[campaign record](../../plans/evidence/erts-otp-service/run-result.json) and
[console capture](../../plans/evidence/erts-otp-service/serial.txt) retain the
signed image, kernel, firmware, resource policy and exact launch observations.
Console captures normalize CRLF to LF for Git storage; the
[capture ledger](../../plans/evidence/erts-otp-service/capture-format.json)
records both original and stored byte identities.
The runner requires the Erlang verdict, phase markers, structured log IDs,
intentional ERTS terminal diagnostic and kernel abort of the exact BEAM ASID.

## Executed behavior and limits

The real supervisor starts one permanent worker. `which_children`,
`get_childspec` and `count_children` validate the live tree. Synchronous
increments sum to 500500; a cast adds 10 and a subsequent call must return
500510. `sys:get_state`, suspend, state access while suspended, resume and a
subsequent call all succeed. A 25 ms timer addressed to the server produces a
reply carrying that state. All three Erlang processes remain alive until
explicit `halt(abort)`. The verdict qualifies this structure and interaction;
child failure/restart, ordinary process retirement and VM teardown remain open.

The signed executable embeds fifteen modules: upstream `erlang`, eleven
upstream support modules, and three probe modules compiled by the recorded host
compiler. Support modules use pinned Git blobs from OTP commit
`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`: `erts_internal` and
`persistent_term` from the preloaded directory; `lists`, `maps`, `gen`,
`proc_lib`, `gen_server`, `supervisor`, `sys`, `logger` and `logger_config`
from the shipped bootstrap libraries. Their origin and digests are recorded
individually. This does not claim that those shipped bootstrap files were
recompiled from OTP 29.1.2 library sources. No substitute OTP implementations,
unauthenticated search paths or new OS compatibility layer are introduced.

The OTP selection compiles every experimental core provider and the C entry
with upstream `SMALL_MEMORY`. Its default allocator selection avoids most
alloc-util carriers, timer preallocation is reduced, and timer-wheel bits
are 12 rather than 14. The existing native argument profile still applies.
Per-module requested-byte diagnostics now use `erts.boot`. Before the probe
module loads, they report 2,636,071 live requested bytes and a 2,681,856-byte
peak; these counters exclude allocation headers and other Rust heap users.
This finite capsule fits the current 4 MiB launch heap. General heap growth,
larger applications and sustained pressure still need qualification.

Real logger modules perform their default-level checks during supervisor
startup. There is no OTP logger process in this capsule. Native runtime text
continues through `erts.runtime`, and Erlang displays use the common console;
OTP event sinks, file separation and network publishing remain open.

## Failures retained separately

Three earlier guest attempts fail and remain distinct from the final pass:

| Attempt | Observation | Subsequent change |
| --- | --- | --- |
| 1 | Allocation failure while loading modules: `error=1 operation=1 type=180 size=139232` (`ERTS_ALC_T_CODE`) | Remove unused binary/ETS/error helper modules and load larger modules first |
| 2 | All fifteen modules load; scheduler startup fails with `error=1 operation=0 type=150 size=263399` (`ERTS_ALC_T_TIMER_WHEEL`) before the Erlang entry runs | Select upstream `SMALL_MEMORY` consistently for this workload |
| 3 | Supervisor, service, calls and system messages execute; probe fails by matching a bare map against `{ok, Map}` from `get_childspec/2` | Correct the probe's return-value match |

The first two runs establish allocation exhaustion at those boundaries;
they do not independently distinguish fragmentation from total capacity.
Removing modules/reordering alone did not get the workload into execution.
The later successful small-memory build does not close general heap sizing.
The third failure is a probe error, and the existing unexpected-exit fence
rejects it before unqualified ordinary process cleanup.

The [historical source index](../../plans/evidence/erts-otp-service/historical-sources.json)
maps exact preserved sources to each failed build ledger. Adjacent
`attempt1-*`, `attempt2-*` and `attempt3-*` records preserve their build commands,
results and full console captures. Shared initial sources are stored once;
their digests were checked against all three historical ledgers. Each failed
campaign ends at its original observation deadline.

A full host campaign also stops before guest execution because its Picolibc
argument names an empty historical directory. Its
[diagnostic](../../plans/evidence/erts-otp-service/host-failure-c-hello-build.txt)
and [result](../../plans/evidence/erts-otp-service/host-failure-result.json)
remain preserved. The final campaign uses the clean pinned checkout at
`.dependencies/picolibc`.

## Reproducibility and next gates

| Artifact | SHA-256 |
| --- | --- |
| Final unsigned ELF, 3,232,264 bytes | `b66acb86e13b7f6bc0d920fe351f16eff4e6bbbce3dcff1ed021755be89ce289` |
| Compiled OTP probe module | `784cbd445fac868be022e90312dbc8cac97aa794e9995602216155cc09bb877d` |
| Rebuilt default arithmetic ELF | `ff4732790b9819094cac2b6cbe4c288511c67227b503f5e7ffb95c818429abdc` |

Two fresh OTP builds produce identical executable bytes. The
[build](../../plans/evidence/erts-otp-service/build-result.json),
[reconstruction](../../plans/evidence/erts-otp-service/rebuild-result.json) and
adjacent command records capture their identities. The
[default build](../../plans/evidence/erts-otp-service/default-boot-result.json)
reproduces the previously executed arithmetic image byte-for-byte; the other
workloads retain their original compiler profile. Python syntax and Git
whitespace checks pass. No Rust changes are part of this checkpoint.

The [execution contract](../../reference/erts-boot-probe.md) gives current
commands and retained-owner boundaries. Full `erl_start`/application startup,
ordinary process retirement and restart, general module loading/purge,
managed GC failure paths, native stack-bound reporting, driver/NIF/socket/file
dispatch, periodic time correction and orderly shutdown remain open. The next
execution step is minimal OTP application startup and process retirement.
