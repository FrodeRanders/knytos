# First official BEAM execution on Knytos — 2026-12-04

OTP 29.1.2's actual BEAM interpreter now executes an authenticated Erlang
module on native AArch64 Knytos. The probe recursively sums 1 through 1000,
prints `{knytos_beam_boot,500500}` through the real `erlang:display/1`, and
calls `erlang:halt(abort)`. This closes the first-execution experiment, while
M5's full OTP startup and lifecycle qualification remain open.

The final fresh build passed **12 signed fixtures and three negative controls**
in one two-vCPU QEMU guest. The ordinary C survivor ran after the BEAM domain
aborted. The controls reject TLS, an unsupported Unix `open` import and a
tampered signed executable. An earlier focused prototype also produced the
Erlang result. These are execution demonstrations, not full VM or cleanup
qualification.

## Executed path

The experimental entry initializes the actual opcode/BIF table and term
formatter, loads the pinned upstream `erlang` preload and the probe, commits
the actual code index, and creates the first process through
`erl_create_process`. Standard normal/dirty/auxiliary scheduler entry and the
system-message dispatcher use the native ethread adapters. Startup becomes the
real managed poll participant, preserving the sole CQ-zero reader. Actual
thread-progress registration and interpreter scheduling execute; no substitute
VM, success BIF or hand-constructed interpreter instruction stream is used.

Both BEAM modules are embedded in read-only signed ELF storage. The upstream
`erlang` preload is checked against Git blob
`f5fd07888d8a38969331f462a5a355301b600b59` at OTP revision
`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. It activates the real BIF export
stubs. The probe's [disassembly](../../plans/evidence/erts-first-beam/module-disassembly.txt)
retains its recursive arithmetic and calls to `display/1` and `halt/1`.

The final ELF is **3,063,120 bytes**. The build recompiles 167 real core and
bundled-library objects with one experimental selection, including callers
of inline heap-factory code. Native socket/terminal NIFs and Unix crash-dump
code are excluded. SDK ELF validation enforces static AArch64 layout and
non-writable executable segments. The default component-qualification export
does not apply this experimental patch.

Structured records are observed under `erts.boot`, and an actual formatted
runtime info record is observed under `erts.runtime`. The latter bridges
formatted native text directly to Knytos logging before an OTP logger process
exists. General OTP logger term events and independent file/network sinks
remain open.

## Validation and artifact identities

| Artifact | SHA-256 |
| --- | --- |
| Unsigned validated ELF | `ff4732790b9819094cac2b6cbe4c288511c67227b503f5e7ffb95c818429abdc` |
| Compiled Erlang probe | `b84d9131023d5ae1e7d079424a79fe020fdf0a1bbc7524b9ba816fff3150f251` |
| Pinned upstream erlang preload | `f4827ebcdb5c66bf96e34ee832783905fc5a7795286a154d00434c5cfa723fa7` |

The [build record](../../plans/evidence/erts-first-beam/build-result.json) and
[commands](../../plans/evidence/erts-first-beam/build-commands.json) preserve
source, object, archive, compiler, module and link-map identities. The
[campaign result](../../plans/evidence/erts-first-beam/run-result.json) records
the signed image, kernel, firmware, resource policy and guest arguments. Its
build-manifest digest identifies the validated build record above. The full
[console capture](../../plans/evidence/erts-first-beam/serial.txt) includes:

```text
[log level=INFO id=erts.runtime] official BEAM native formatted log bridge
[log level=INFO id=erts.boot] BEAM probe: runnable Erlang process published; starting real ERTS cohort
{knytos_beam_boot,500500}
[erts] terminal exit code=-2 flush=0 initialized=1 message=
[log level=ERROR id=c.runtime] [c-runtime] abort
Aborting user address space 28
```

A second fresh reconstruction with the current builder produces a byte-identical
ELF and probe module. Its [record](../../plans/evidence/erts-first-beam/rebuild-result.json)
and [commands](../../plans/evidence/erts-first-beam/rebuild-commands.json) additionally
capture SDK header hashes and compiler, linker, archiver and host-generator
identities. The validated original record remains separate.

All these final records belong to ASID 28; the survivor launches as ASID 29.
The runner requires the Erlang verdict, intentional ERTS abort diagnostic and
kernel abort of the exact launched ASID. It also checks both structured log
IDs. Python syntax checks pass. There are no Rust changes in this batch.
Reconstruction commands and the current scope are in the
[execution contract](../../reference/erts-boot-probe.md).

## Preceding failures

The [attempt index](../../plans/evidence/erts-first-beam/attempts.json) retains
each signed-image/kernel identity and outcome. Attempts 1–9 failed their
observation deadline after the guest's terminal rejection; attempt 10 is the
first focused execution success. Full console/result captures are retained
separately in the [failed records](../../plans/evidence/erts-first-beam/failed/).

| Attempt | Observed stop |
| --- | --- |
| 1 | Startup export-creation guard during actual interpreter initialization |
| 2 | Startup export-accounting completion guard; the exploratory edit had also disabled accounting updates |
| 3 | Tracer-table clear guard after the actual loader accepted the module |
| 4 | Static-only heap-factory guard after runnable-process publication |
| 5–6 | Startup-only atom guard on the worker path |
| 7 | Literal-release blocking guard in the scheduler path |
| 8 | Live-process deletion guard before any completion verdict |
| 9 | Earlier unexpected-process-exit gate; the term-format hook was still unset, so the Erlang exception reason was not captured |

Source inspection found that the upstream preload activates BIF stubs and
that the native prerequisite path deliberately leaves the term formatter
unset. Adding the pinned preload and formatter hook produced attempt 10's
result. Those two changes were made together; the earlier captures do not
independently establish each one's causal contribution to the observed exit.
The exploratory generated source/object trees were edited between attempts;
exact source trees for those first attempts are unavailable. Their image
digests and complete observed console/result captures remain preserved.

The first scripted preparation also failed before guest boot because its
patch omitted the Unix-port guard, exposing `MAXPATHLEN`. Its full
[compiler log](../../plans/evidence/erts-first-beam/failed/preparation-core.txt)
and [commands](../../plans/evidence/erts-first-beam/failed/preparation-commands.json)
are retained. A private incremental build omitted the pinned host-YCF override
and failed on its Make prerequisite; the
[diagnostic](../../plans/evidence/erts-first-beam/failed/host-generator-prerequisite.txt)
is retained. The successful builder supplies that generator path explicitly
and rebuilds all selected providers.

## Limits and next execution work

The VM graph and native roster retain runtime lifetime until explicit domain
abort. No C graph teardown, scheduler joins or orderly OTP shutdown is claimed.
Unexpected process exit rejects before ordinary exit cleanup; reactor wait
admission rejection is terminal rather than a retry loop. Existing C16/C18
owner families retain their cleanup qualification boundaries.

Full `erl_start`/OTP application boot, general module loading/purge, process
retirement, managed GC failure paths, native stack-bound reporting, driver/NIF/
socket/file dispatch and periodic time correction remain open. Unsupported
debugger, Unix-port and memory-accounting operations reject explicitly. No
Unix signal backend is added. The next execution work is a bounded Erlang
message/timer workload and minimal OTP startup, followed by interface and
lifecycle qualification.
