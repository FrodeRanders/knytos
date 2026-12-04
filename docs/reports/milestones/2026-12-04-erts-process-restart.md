# Official BEAM process exit and supervised restart — 2026-12-04

The signed native BEAM experiment now executes ordinary Erlang process exit
and real OTP permanent-child restart. It runs **32 normal monitored exits**,
**32 killed/replaced gen_server workers**, validates **64 cancelled exit
timers**, and stops the supervisor tree in order. The real OTP logger backend
routes all 32 supervisor reports to a dedicated Erlang handler with original
PID/domain metadata. Native process-local cleanup records use `erts.process`.

The final two-vCPU QEMU campaign passes **12 fixtures and three negative
controls**, including a C survivor after BEAM's deliberate abort. M5 remains
in progress: this qualifies a bounded process-local path, not full application
boot or orderly native VM shutdown.

## Runtime and cleanup boundary

Only `build-boot-probe.py --workload restart` applies the additional
`otp-29.1.2-process-exit-probe.patch`. After the common experimental patch,
it removes the ordinary-exit and process-deletion fences and adds a bounded
completion log after the real deletion body. There are no replacement exit,
monitor, supervisor or resource-release implementations. Existing `boot`,
`messages` and `otp` selections keep their fences.

Upstream's actual process owner remains protected by its locks/references
through the exit continuation, including reduction yields, timer cancellation,
table deletion, monitor/link notification and local cleanup. The deletion body
releases queued messages, inactive PSD wrappers, off-heap references, heaps
and dictionary state. Its new diagnostic runs while the caller still owns
the process structure and main lock, after local cleanup has returned. It
does not authorize final process-structure refcount release or physical
retirement. Deferred upstream references retain that separate responsibility.
The existing [C18 owner family](../../reference/cleanup-recovery.md#receipt-coverage-map)
records this bounded qualification; C16 native worker/stack ownership is unchanged.

Each normal child retains an 8 KiB binary in its dictionary, leaves a binary
message unread, arms a 60-second timer, then returns normally. The parent
requires `DOWN` with reason `normal` and `read_timer` returning false. Each
supervised worker stores and returns the binary as state, arms a timer, and
is killed through Erlang's `exit(Pid, kill)`. The parent requires `killed`,
the cancelled timer, a new PID, matching `which_children` identity and fresh
zero state. These are Erlang runtime signals; no Unix signal backend is added.

After 32 replacements, `gen_server:stop(Sup, shutdown, 2000)` stops the final
worker and supervisor. The driver checks their monitors and the supervisor's
linked exit. Acceptance requires **66 distinct process-local cleanup records**:
32 normal children + 32 killed workers + final worker + supervisor. The
driver, logger table, code, VM roots and six native participants retain domain
lifetime. The driver then calls `halt(abort)`; no native scheduler joins,
full VM teardown or OS frame release is claimed.

## OTP log routing

The capsule includes actual pinned `ets` and `logger_backend` modules in
addition to the earlier OTP support set. Their Git blobs are respectively
`ee191aeb2f8281be913217382db07ce0670b9a87` and
`ba030c6c6f4d1a5f405787b9804ca8bc540d7897` from the pinned OTP checkout's
shipped bootstrap libraries. The driver owns the real logger ETS table and
bootstraps primary/handler configuration with upstream `logger_config`.
The real logger/backend invokes the configured handler in producer context;
the handler sends the complete term-valued event to its configured recipient.

For every restart, the driver checks error level, `{supervisor,child_terminated}`
label, the actual supervisor PID, `[otp,sasl]` domain, `killed` reason and exact
old child PID. These events are consumed as a separate Erlang flow rather
than relying on console rendering. Native lifecycle diagnostics still reach
the shared console with the independent structured ID `erts.process`.
The capsule does not start `logger_server`, qualify the public management API
or provide file/network persistence. Those remain integration work.

## Campaigns, failure and reproducibility

The final capture contains:

```text
{beam_restart_phase,normal_exits_pass,32}
{beam_restart_phase,logger_reports_pass,32}
{beam_restart_phase,supervisor_stop_pass}
{knytos_beam_restart,32,32,cleanup_pass}
[erts] terminal exit code=-2 flush=0 initialized=1 message=
[log level=ERROR id=c.runtime] [c-runtime] abort
Aborting user address space 28
```

The [final result](../../plans/evidence/erts-process-restart/run-result.json)
and [console capture](../../plans/evidence/erts-process-restart/serial.txt)
retain the exact launch, signature, kernel, firmware and policy identities.
Console captures normalize CRLF to LF for Git storage; the
[capture ledger](../../plans/evidence/erts-process-restart/capture-format.json)
records original and stored byte identities.

The initial focused campaign passes without explicit timer-reference checks.
Its separate result, console, build records and exact source snapshots remain
under `initial-*` in the same evidence directory. Snapshot digests match that
build's input ledger. The strengthened full campaign executes all Erlang
checks successfully but fails host acceptance because its checker incorrectly
expects 67 cleanup records. The actual count is 66, with 66 unique PIDs. That
[failed result](../../plans/evidence/erts-process-restart/count-failure-run-result.json),
[capture](../../plans/evidence/erts-process-restart/count-failure-serial.txt),
build records and exact checker remain separate. Its survivor was not launched.
Correcting the checker count changes no executable bytes or guest deadlines.

| Artifact | SHA-256 |
| --- | --- |
| Final unsigned ELF, 3,283,792 bytes | `580de62b239308dba252c690997ac519f5c3ae474ae65498ec5c89026ebad6b2` |
| Compiled restart probe | `cb4eb5242f787dd68382f6cd523779c0a609fe446bf1027451b98684976bb1c1` |
| Rebuilt earlier OTP-service ELF | `b66acb86e13b7f6bc0d920fe351f16eff4e6bbbce3dcff1ed021755be89ce289` |

The [final build](../../plans/evidence/erts-process-restart/build-result.json)
matches two preceding independent builds byte-for-byte; the
[rebuild record](../../plans/evidence/erts-process-restart/rebuild-result.json)
retains the earlier checker identity, whose only later change is 67 to 66.
The [previous OTP selection](../../plans/evidence/erts-process-restart/previous-otp-result.json)
reproduces its previously executed executable exactly. Commands and full
input/object identities are preserved alongside these manifests.

Two [manifest controls](../../plans/evidence/erts-process-restart/manifest-controls.json)
reject a missing `process_exit` selection or disabled `small_memory` before
campaign-directory creation. Python syntax, evidence hashes and Git whitespace
checks pass. No Rust changes are part of this checkpoint.

Full `erl_start`/application startup, general managed-process/NIF/literal and
GC-failure cleanup, multiple normal schedulers, driver/file/socket dispatch,
public logger configuration and persistent sinks, and orderly VM/native
worker shutdown remain open. Minimal OTP application startup is the next
execution step; this bounded process-local qualification does not close those
interface and lifecycle gates.
