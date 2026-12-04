# Official BEAM process messages and timers — 2026-12-04

The native official BEAM experiment now runs an Erlang parent and child through
**1,000 round trips**, validates echoed tuples/lists/260-byte binaries, checks
the child's count and checksum, and preserves an unrelated mailbox message
through selective receive. It then executes actual Erlang timer delivery,
cancellation and receive timeouts. The existing native interpreter, adapter
and experimental OTP patch supply this execution path.

The final signed two-vCPU QEMU campaign passes **12 fixtures and three negative
controls**, including the ordinary C survivor after BEAM's explicit domain
abort. It prints:

```text
{beam_message_phase,ping_pong_start}
{beam_message_phase,ping_pong_pass}
{beam_message_phase,timers_start}
{beam_message_phase,timers_pass,103,5,45}
{knytos_beam_messages,1000,500500,timers_pass}
[erts] terminal exit code=-2 flush=0 initialized=1 message=
[log level=ERROR id=c.runtime] [c-runtime] abort
Aborting user address space 28
```

The records belong to the authenticated BEAM domain, ASID 28. The survivor
launches as ASID 29 and exits with zero remaining C allocations. The BEAM
experiment itself retains runtime lifetime through whole-domain abort; it
does not claim ordinary VM teardown or scheduler joins.

## Workload and acceptance

The Erlang source uses its own exported child entry and upstream `erlang`
BIFs. Both modules remain embedded in authenticated read-only executable
storage. The native cohort and single normal ERTS scheduler match the first
BEAM execution profile. Erlang processes share the VM address space; their
message routing, binary references and timer wheels execute actual ERTS code.

Each round trip checks the complete payload. The parent and child separately
accumulate a checksum of 500500, and the child reports exactly 1000 requests.
After reporting, the child remains in a receive loop and replies to a later
timer message. It does not enter the still-unqualified ordinary process-exit
cleanup path.

Timer checks exercise:

- A self-addressed `send_after(25, ...)`, with at least 25 ms elapsed and
  cancellation reporting false after delivery.
- Successful cancellation of a pending 60-second timer, with no delivery
  observed during the remaining workload.
- A 100 ms selective receive while 50 unrelated timer messages are scheduled
  over one second. Acceptance is 100–749 ms, at least two retained unrelated
  messages and some future timers still cancellable. Repeated deadline resets
  would extend this wait beyond the acceptance bound. The final observation is
  **103 ms**, **five messages** and **45 cancelled future timers**.
- A timer addressed to the child, followed by its reply to the parent.

These are finite functional checks. Sustained timer pressure, multiple normal
schedulers, timer-admission failure and managed GC failure handling remain open.
The elapsed-time acceptance bound was fixed before the final campaign; it is
not a performance comparison.

## Build, controls and reproducibility

`build-boot-probe.py --workload messages` selects `knytos_message_probe` and
records its name, source and compiled-module identity. `boot` remains the
default. The generated preload name selects the actual authenticated module;
the common C entry still uses the real loader, process constructor and scheduler.
The runner requires an explicit recognized workload in the current build
manifest and checks the corresponding fixed Erlang verdict, intentional ERTS
abort diagnostic, kernel abort of that exact ASID and structured log IDs.

Two host admission controls reject missing and unknown workload selections
before campaign-directory creation. No compatibility default fills an absent
manifest field. Historical build/run records remain preserved.

| Artifact | SHA-256 |
| --- | --- |
| Final unsigned ELF, 3,067,216 bytes | `b2f8a33ede15aae3c233a00a642751eba009b750dab6bfb7ae1c126b2e866326` |
| Compiled message/timer module | `b9852bf8fb8714d503d66c8d2d71869f43303146b802db80688e74513de3f92b` |
| Rebuilt default arithmetic ELF | `ff4732790b9819094cac2b6cbe4c288511c67227b503f5e7ffb95c818429abdc` |

Two fresh message-workload builds produce identical ELF and module bytes.
A fresh default build reproduces the previously executed arithmetic ELF and
module byte-for-byte. The [build record](../../plans/evidence/erts-message-timers/build-result.json),
[reconstruction](../../plans/evidence/erts-message-timers/rebuild-result.json),
[default build](../../plans/evidence/erts-message-timers/default-boot-result.json),
and their adjacent command records preserve the identities. The
[final campaign](../../plans/evidence/erts-message-timers/run-result.json) and
[console capture](../../plans/evidence/erts-message-timers/serial.txt) preserve
signed-image, kernel, firmware, resource-policy and launch observations.
The [disassembly](../../plans/evidence/erts-message-timers/module-disassembly.txt)
records actual sends, receives and timer BIF calls. The
[manifest controls](../../plans/evidence/erts-message-timers/manifest-controls.json)
preserve the two rejected submissions. Python syntax and Git whitespace checks
pass; there are no Rust changes.

The earlier focused run also passes, using two short noise timers and a 30 ms
receive lower-bound check. Its [capture](../../plans/evidence/erts-message-timers/initial-serial.txt),
[result](../../plans/evidence/erts-message-timers/initial-run-result.json) and
[exact Erlang source](../../plans/evidence/erts-message-timers/initial-knytos_message_probe.erl)
remain distinct from the final stronger deadline test. The preserved source
matches that initial build's recorded source digest. No failed guest run
occurred in this batch.

The [execution contract](../../reference/erts-boot-probe.md) gives current
build/run commands and lifetime boundaries. Full `erl_start`/OTP application
startup, general module loading/purge, ordinary process/VM retirement, native
stack-bound reporting, driver/NIF/socket/file dispatch, periodic correction and
orderly shutdown remain open. The next execution work is minimal OTP startup
and supervised service behavior.
