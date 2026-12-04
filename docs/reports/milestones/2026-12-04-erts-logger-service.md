# Official BEAM native OTP logger service — 2026-12-04

Native BEAM now starts the real upstream `logger_server` and configures it
through public OTP logger APIs. **60 events from four producer processes**
reach a combined console sink while independent alpha/beta sinks receive
**20 and 30 events**, reflecting a live level change. The server and its
owned ETS table stop normally after all handlers and sink processes retire.
The final signed two-vCPU QEMU campaign passes **12 fixtures and three negative
controls**, including a C survivor after BEAM's deliberate abort.

This is a kernel prerequisite and an extension of userspace log separation.
Full kernel/stdlib boot, native file/network log sinks and orderly VM shutdown
remain open. M5 is still in progress.

## Kernel startup finding and selected prerequisite

OTP 29.1.2's `kernel` module implements both the application and supervisor
callbacks. In pinned source blob `09281afbf76067aaa18646baa4c17877e678ebb3`,
even the `mode=minimal` supervisor list includes code, standard-error, file,
on-load, signal-event, user, logger, config/reference and safe-supervisor
services. `kernel:start/2` also initializes logger configuration, command-shell
state and the signal handler. Full native kernel startup therefore needs real
code/file/console backends and native lifecycle treatment of Unix-facing parts.
This batch brings up the actual logger service as one prerequisite; it does
not remove those children or claim the kernel application has started.

The `logger` capsule uses the existing small-memory/process-exit selection.
It embeds pinned shipped bootstrap modules for logger server, simple handler,
proxy, overload policy, filters, formatter, code and queue alongside the
existing support set and proplists. Each module's Git blob and SHA-256 are
checked/recorded. No added logger/support Erlang module is patched, and no
logger server, table or asynchronous configuration implementation is synthesized.

## Service, routing and lifetime checks

`logger_server:start_link/0` starts the real server, which must own the named
logger ETS table. Its actual bootstrap simple handler is observed and removed
through `logger:remove_handler/1`; normal exit is confirmed before event
production. Standard formatter output and simple-handler replay are not part
of this workload.

The probe uses public APIs to set primary level, add/get/configure/remove
handlers and set producer process metadata. Three custom handlers deliver
complete event terms to three independently monitored Erlang sink processes.
Alpha/beta filter on `log_id`; the combined sink receives both and renders
each event to the common console. Events preserve originating PID,
`stream_owner`, log ID and domain metadata. Every routed event's sink PID,
producer PID, sequence, level and domain are checked, with duplicate rejection.

| Phase | Produced info events | Alpha sink | Beta sink | Combined console |
| --- | ---: | ---: | ---: | ---: |
| Initial levels | 40 | 20 | 20 | 40 |
| Alpha handler changed to error | 20 | 0 | 10 | 20 |
| Total | 60 | 20 | 30 | 60 |

An invalid alpha level update must return an error and preserve its previous
`all` level. The valid update to `error` changes only that sink's admission;
alpha info events remain in the combined stream. The probe verifies all
**110 sink deliveries**, while the host independently checks 60 unique
console tuples, four originating PIDs and 30 events per log ID.

After producers finish normally, public handler removals must complete their
callbacks before sinks stop. Configuration captures observer and recipient
PIDs directly; callbacks do not reconstruct an owner through a name lookup.
Normal sink monitors and logger exit are required, followed by absence of
both the registered logger process and its ETS table.

The 17 actual process-local cleanup records cover eight configuration workers,
four producers, three sinks, the bootstrap simple handler and logger server.
The [C18 owner-family row](../../reference/cleanup-recovery.md#receipt-coverage-map)
records that bounded lifecycle. Code, persistent logger metadata and the six
native participants retain domain lifetime. These local observations grant no
native stack, final process-structure refcount or physical-frame retirement
authority. Allocation/unsupported-operation failure remains terminal without
replay or partial cleanup claims.

## Campaign and reproducibility

The final BEAM domain is ASID 28. Its console contains 60 events such as
`{beam_logger_event,info,Pid,alpha,#{sequence=>N}}`, and ends with:

```text
{beam_logger_phase,service_started}
{beam_logger_phase,routing_pass}
{beam_logger_phase,service_stopped}
{knytos_beam_logger,60,20,30,routing_pass}
[erts] terminal exit code=-2 flush=0 initialized=1 message=
[log level=ERROR id=c.runtime] [c-runtime] abort
Aborting user address space 28
```

The [final result](../../plans/evidence/erts-logger-service/run-result.json)
and [console capture](../../plans/evidence/erts-logger-service/serial.txt)
preserve exact signed-image, kernel, firmware, resource-policy and launch
observations. Acceptance requires the verdict/phases, independent event counts,
17 unique cleanup records, structured log IDs, intentional ERTS terminal
diagnostic and exact-ASID kernel abort. The survivor runs as ASID 29 and exits
with zero remaining C allocations. No guest campaign fails in this batch.

The initial focused pass remains separately under `initial-*`, including exact
probe/checker snapshots verified against its build ledger. The final probe
passes callback observer identity in configuration instead of using the
initial test's registered observer name; the host checker adds event/cleanup
count validation. Console captures normalize CRLF to LF for Git storage, with
original/stored identities in the [capture ledger](../../plans/evidence/erts-logger-service/capture-format.json).

| Artifact | SHA-256 |
| --- | --- |
| Final unsigned ELF, 3,358,216 bytes | `98aa48319a17eacd86b3e521b7e5125325387db0efbc3be287b2e82ff8e4e725` |
| Compiled logger probe | `bf607783aa6ebca4332bbf46c134079d8ab28df4d60986a0e5d02fd6eba41d76` |
| Rebuilt prior init ELF | `3dd7c1efc6f27e3262aa920d2c0e2e06893a1d451cb85c67d2de26bbfd49b74e` |

Two fresh logger builds produce identical executable bytes; see the
[build](../../plans/evidence/erts-logger-service/build-result.json) and
[reconstruction](../../plans/evidence/erts-logger-service/rebuild-result.json).
The [prior init selection](../../plans/evidence/erts-logger-service/previous-init-result.json)
reproduces its previously executed executable. Adjacent command records retain
source/compiler/link identities. Two [manifest controls](../../plans/evidence/erts-logger-service/manifest-controls.json)
reject missing logger-service selection and disabled small-memory selection
before campaign-directory creation. Python syntax, evidence/source hashes and
Git whitespace checks pass. No Rust changes are included.

The [execution guide](../../reference/erts-boot-probe.md) gives current commands
and boundaries. File/network/persistent sinks, cross-ASID transport, standard
formatter output, a running proxy and overload pressure, broader configuration
failure handling, full kernel/stdlib startup and native VM shutdown remain open.
This routing test runs in one VM/ASID on one normal ERTS scheduler; it is not a
throughput or multi-scheduler qualification.
