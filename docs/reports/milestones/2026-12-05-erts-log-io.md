# Official BEAM headless standard I/O — 2026-12-05

Native BEAM now adapts standard-I/O compatibility to structured Knytos logs:
**stdout is INFO `erts.stdout`; stderr is ERROR `erts.stderr`**. There is no
interactive terminal or stdin producer. Input and terminal requests reject
instead of waiting for an individual to supply data.

The final signed two-vCPU QEMU campaign passes **12 fixtures and three negative
controls**, including a C survivor after BEAM's deliberate abort. Four Erlang
producers complete 40 formatted records on each route. Unicode, Latin-1,
escaping, bounded long-write framing and output-service teardown also pass.
M5 remains in progress; this is a headless output prerequisite, not full kernel
startup or a persistent logging service.

## Native boundary and actual OTP services

The profile pins OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`.
The [experimental patch](../../../ports/erts/otp-29.1.2-log-io-probe.patch)
adds an explicit native entry to actual `standard_error` source blob
`2a0f2df1aa84d727ec6e405d4e42b0611118d719`. The builder verifies that source and
its logger header in the copied qualified tree before patching. It compiles
the adapted source and pins shipped bootstrap `io`, `io_lib`, `io_lib_format`,
`unicode`, `group` and `supervisor_bridge` modules, alongside existing support.
The public I/O client and formatting modules are unmodified.

Two real supervisor bridges start separate output processes. The stdout
instance registers `user` and becomes the probe's group leader; its children
inherit that group leader. The stderr instance registers `standard_error`.
Both reuse the upstream request loop, character conversion, callback formatting,
option validation and correlated replies. They create no Unix descriptor,
terminal NIF, shell, reader or input capability. The original prim_tty entry
remains separate and is not qualified here.

Only this capsule changes the native `erlang:display_string/2` implementation
to call `knytos_log_event`. Its logical stream argument selects the ID/severity.
The C compatibility layer's shared stdout/stderr object is not used to identify
the stream. Kernel LP/ASID remains the source identity; these log IDs neither
identify an Erlang producer nor grant storage or routing authority.

## Framing, errors and acceptance

The [native framing helper](../../../ports/erts/knytos_erts_io.erl) accepts at
most 4096 encoded bytes per request. It decodes the configured Unicode or
Latin-1 input and prepares every record for one put-chars request before
emitting any. Newlines delimit
records; backslashes, controls and Unicode line separators are escaped. Long
lines split into UTF-8-safe bodies of at most 128 bytes, leaving space for the
structured header inside the existing 256-byte record without truncation.
Empty writes emit nothing; empty lines produce empty records. Separate requests
are framed independently, without a shared partial-line buffer. Compound I/O
batches keep upstream sequential semantics; prior subrequests can already be
logged when a later one fails.

This is a logging policy, not a byte-preserving file or terminal stream.
Malformed/oversized input rejects before emission. Native input, geometry and
terminal newline-mode requests return `enotsup`; rejected option updates leave
the previous configuration intact. The primitive checks its 128-byte bound and
the C API validates UTF-8/control restrictions. No raw-console fallback or
silent truncation supplies a successful I/O reply.

Success acknowledges that synchronous logging consumed the bytes. It is not a
remote-delivery, file-persistence or physical-console receipt. An unexpected
failure after one record could follow earlier accepted records in the same
request; no automatic replay or rollback is provided. Prepared Erlang terms
and C binary borrows remain live through each call and its I/O reply.

## Executed workload and lifetime

The probe confirms separate process identities, group-leader inheritance and
independent Unicode/Latin-1 options. Invalid encoding and terminal-mode updates
reject without partial mutation. Get-line/get-chars, row/column and malformed
Unicode requests reject. A 4097-byte request emits no record.

Four monitored producers, run sequentially under the fixed native heap, each
use real `io:format` with integer/newline formatting to produce ten stdout and
ten stderr records. The host checks every producer/sequence tuple on its
expected route. Additional writes check lambda and Latin-1 e-acute, escaped
tab/CR/backslash and a 300-byte line split into 128/128/44-byte bodies. The total
is **45 INFO stdout records and 41 ERROR stderr records**, with no truncation.
This does not qualify every formatter, pretty-printer, input or error callback.

All producer requests finish before the original group leader is restored and
both bridges stop normally. Upstream `standard_error:terminate/2` uses `kill`
for the output process. Monitors confirm two killed output processes, two
normal bridges and four normal producers; eight unique process-local cleanup
records execute. Registrations are absent afterward.

The [C18 owner-family row](../../reference/cleanup-recovery.md#receipt-coverage-map)
records that finite lifecycle. It grants no native worker join, final
process-structure refcount or physical-frame retirement receipt. Code, bootstrap
logger configuration, root VM graph and native participants retain domain
lifetime through explicit abort. No Rust ownership or kernel cleanup mechanism
is changed.

## Preserved routing failure

The [first focused result](../../plans/evidence/erts-log-io/routing-failure-run-result.json)
and [console](../../plans/evidence/erts-log-io/routing-failure-serial.txt)
remain separate. All Erlang protocol/lifecycle checks reached their verdict,
but the host rejected the run: stdout records were also ERROR `erts.stderr`.
The runtime's [C bridge](../../../ports/libc/bridge.c) intentionally binds both
`FILE *` names to the same console object. The initial adapter compared those
pointers and therefore selected stderr for both routes. The final adapter uses
the validated Erlang stream atom instead.

The failure retains exact patch, probe and checker snapshots plus commands and
build identities. The [source-coverage ledger](../../plans/evidence/erts-log-io/source-coverage.json)
resolves every recorded input against matching current sources or those
snapshots. The final fixture additionally rejects terminal-mode activation and
checks exact total record counts. Its deadlines and the C stream implementation
are unchanged; the failed focused campaign launched no survivor.

## Campaign and reproducibility

The [passing result](../../plans/evidence/erts-log-io/run-result.json) and
[console](../../plans/evidence/erts-log-io/serial.txt) preserve exact signed
image, kernel, firmware, policy and launch identities. Native BEAM is ASID 28.
Representative output is:

```text
[log level=INFO id=erts.stdout] beam_io_unicode λ
[log level=ERROR id=erts.stderr] beam_io_latin1 é
[log level=INFO id=erts.stdout] beam_io_stdout 1 1
[log level=ERROR id=erts.stderr] beam_io_stderr 1 1
{beam_io_phase,routing_pass}
{beam_io_phase,services_stopped}
{knytos_beam_io,40,40,logs_pass}
[erts] terminal exit code=-2 flush=0 initialized=1 message=
Aborting user address space 28
```

Acceptance requires all phases, route/count/framing checks, eight unique cleanup
PIDs, the exact ERTS terminal diagnostic and same-ASID kernel abort. The C
survivor starts as ASID 29 and exits normally with zero remaining C allocations.
The three campaign negative controls cover rejected C thread-local storage,
unimplemented Unix `open` and signature tampering.

| Artifact | SHA-256 |
| --- | --- |
| Final unsigned ELF, 3,362,248 bytes | `e770d17a384d9b93648fe2f1a11d9e317afb1158feccc6eb509c43c311ad422f` |
| Compiled I/O probe | `cfdab7686b506b1ddf7bc10e34b5fc55e0f1903840b505e8025f306a13c6e80f` |
| Rebuilt prior code-server ELF | `e53568c87c6654c3913ec6c7bbf3143ea7b414a20a89dcbfba620df39df05127` |

Two fresh [builds](../../plans/evidence/erts-log-io/build-result.json) and
[reconstructions](../../plans/evidence/erts-log-io/rebuild-result.json) produce
identical executable and probe bytes. The
[prior code-server selection](../../plans/evidence/erts-log-io/previous-code-result.json)
reproduces its previously executed executable. Two
[manifest controls](../../plans/evidence/erts-log-io/manifest-controls.json)
reject missing log-I/O selection and disabled small-memory selection before
campaign creation. Console CRLF-to-LF normalization is recorded in the
[capture ledger](../../plans/evidence/erts-log-io/capture-format.json).
Python syntax, complete source/evidence hashes, documentation links and Git
whitespace checks pass. No Rust changes are included.

The [execution guide](../../reference/erts-boot-probe.md) describes commands and
contracts. Full kernel startup still needs backend selection/group-leader
wiring and native file services. Rich formatter/error behavior, general I/O
failure recovery, captured/subscribed or persistent logs, network sinks,
periodic time refresh and coordinated VM/native shutdown remain open. No
interactive stdin is planned for this headless profile.
