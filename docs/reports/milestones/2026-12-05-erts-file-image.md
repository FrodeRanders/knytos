# Official BEAM read-only release files — 2026-12-05

Native BEAM now runs actual OTP `file_server` and `file_io_server` over a
signed, immutable release image. Public file APIs read configuration and BEAM
bytes, list directories and operate binary, text and raw handles. Seeking,
positional reads, EOF, close, owner death and provider loss execute in the guest.

The final two-vCPU signed QEMU campaign passes **12 fixtures and three negative
controls**, including a C survivor after BEAM's deliberate abort. Twenty unique
process-local cleanup records execute. M5 remains in progress: this qualifies
release-image access, with writable storage and complete kernel startup still
open.

## Actual OTP services and native acquisition

OTP 29.1.2 remains pinned at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`.
The [file patch](../../../ports/erts/otp-29.1.2-file-image-probe.patch) changes
the primitive provider in `file_server`, the provider open in `file_io_server`
and raw-open dispatch in `file`. It adds an explicit image request to the
already adapted primitive loader. The public file client and upstream file-I/O
request, buffering, encoding and client-monitor loops remain in use. The builder
checks pinned source blobs before applying patches:

| Source | Git blob |
| --- | --- |
| `file.erl` | `bac83444cf5974b3f9a14057f5b4f4ec8c792001` |
| `file_server.erl` | `d11bdd6ef68b910cd1f51ad46125313fd72a9df6` |
| `file_io_server.erl` | `956fcd7d60bb95d9e47cecdccc08cc84434458eb` |
| `erl_prim_loader.erl` | `0c472fa9e30cccc74d9ca448d0355d1059389462` |

Actual embedded init reaches started status before the probe starts the file
server through its public API. Starting it without the image provider returns
`enodev` and leaves no registration. With the loader running, startup succeeds.
This capsule does not yet start the file server under a full kernel supervisor.

The immutable map contains `/capsule/data.bin` (1024 bytes, sum 130560),
`/capsule/config/sys.config` and a compiled `knytos_code_payload.beam`. All are
embedded in the executable and covered by its launch signature. Existing image
validation limits the map to 64 files and 1 MiB, with canonical absolute ASCII
paths of at most 256 bytes. Directories and metadata derive from those bytes.
The BEAM asset is read and its FOR1/BEAM header checked; this capsule does not
load that asset as code. The earlier code-server capsule qualifies that separate
path.

## Cursor lifetime and failure behavior

The [native adapter](../../../ports/erts/knytos_erts_file.erl) captures file
bytes and metadata in one request against the exact monitored loader PID.
There is no name-based replay. Each open prepares a cursor with the immutable
snapshot, exact opener, fresh token and owner monitor before publishing the
descriptor. Its opener retains the cursor monitor. Normal file handles use the
upstream file-I/O process, which owns this cursor and monitors its client.
Raw descriptors accept reads, seeks and close only from their opener. These
are API ownership rules within one trusted Erlang VM, not a security boundary
between Erlang processes.

Correlated cursor requests retain the same snapshot. Scalar positional reads
preserve the current offset; rejected seeks preserve it too. Close waits for
the exact cursor's terminal monitor before success. A closed descriptor rejects
without reopening or replay. Client death terminates the normal file-I/O process
and its nested cursor; raw-owner death terminates its cursor directly. The probe
observes both levels of the normal ownership graph before releasing its client.

After the file server stops normally, the probe shuts down the exact loader and
observes its terminal monitor. New direct image reads and raw opens return
`enodev`. An already-open raw cursor still reads its captured bytes and closes
normally. Accepted snapshots do not depend on continued provider availability.
The finite workload retains its two-second watchdog; no timeout authorizes
replay, cursor reuse or native cleanup.

Writes, write opens and mutations reject with `erofs`. Missing paths return
`enoent`, traversal `einval`, directory reads `eisdir` and regular-file listing
`enotdir`. Unsupported metadata options, cwd mutation, raw line/vector reads,
sync and other unsupported callbacks return `enotsup`. RAM-file opens reject.
Rejected operations preserve file contents and cursor position. There is no
host filesystem, Unix descriptor namespace or successful persistence stub.

Text reads use `io:get_line(FilePid)` against explicit image-file handles. They
introduce no interactive stdin. The previous headless output policy remains
stdout INFO `erts.stdout`, stderr ERROR `erts.stderr`, with input requests
rejected on those output services.

## Executed cleanup and acceptance

The [probe](../../../ports/erts/tests/knytos_file_probe.erl) checks whole-file
reads, binary path conversion, listing, regular/directory metadata, virtual cwd,
negative paths, binary/text/raw handles, EOF, seeking, scalar positional reads,
wrong-owner rejection, explicit close, owner death and provider loss.

Twenty unique local cleanup records cover two boot helpers, one watchdog,
one rejected file-server start, one stopped file server, two explicitly closed
normal handles with their two cursors, one explicitly closed raw cursor,
one rejected borrower, one normal client/file-I/O/cursor trio,
one raw owner/cursor pair, two failed-open file-I/O processes, one surviving
snapshot cursor and the stopped loader. Exact monitors confirm the expected
normal or shutdown result at the observed ownership edges.

The [C18 owner-family row](../../reference/cleanup-recovery.md#receipt-coverage-map)
records this finite lifecycle. It grants no native worker join, final
process-structure refcount or physical-frame retirement receipt. The root VM,
code, logger configuration and native cohort retain domain lifetime through
explicit abort. No Rust ownership, kernel cleanup or syscall interface changes.

The [passing campaign](../../plans/evidence/erts-file-image/run-result.json)
and [console](../../plans/evidence/erts-file-image/serial.txt) retain exact
kernel, firmware, signed-image, resource-policy and launch identities. Native
BEAM is ASID 28. Representative output is:

```text
{beam_file_phase,service_started}
{beam_file_phase,namespace_pass}
{beam_file_phase,handles_pass}
{beam_file_phase,peer_loss_pass}
{beam_file_phase,service_stopped}
{beam_file_content,1024,130560}
{knytos_beam_file,1024,handles_pass}
[erts] terminal exit code=-2 flush=0 initialized=1 message=
Aborting user address space 28
```

Acceptance requires all phases, the exact content marker and verdict, twenty
unique cleanup PIDs, the ERTS terminal diagnostic and same-ASID kernel abort.
The C survivor launches as ASID 29 and exits normally with zero remaining C
allocations. Negative controls reject C thread-local storage, unimplemented
Unix `open` and signature tampering. Erlang image access does not make C `open`
available.

## Reproducibility and remaining gates

| Artifact | SHA-256 |
| --- | --- |
| Final unsigned ELF, 3,461,000 bytes | `13257136e81ff94b16a6ca4cc94ea63c2249136ea0fc6ed89df1afc98a7bea05` |
| Compiled file probe | `fc953ed2891cd3cc9255b2963979151be8bfb7ff542caf50ab947e3eb5b0c175` |
| Rebuilt prior headless I/O ELF | `e770d17a384d9b93648fe2f1a11d9e317afb1158feccc6eb509c43c311ad422f` |

Two fresh [builds](../../plans/evidence/erts-file-image/build-result.json) and
[reconstructions](../../plans/evidence/erts-file-image/rebuild-result.json)
produce identical executable and probe bytes. The
[prior I/O selection](../../plans/evidence/erts-file-image/previous-io-result.json)
reproduces its previously executed executable. Two
[manifest controls](../../plans/evidence/erts-file-image/manifest-controls.json)
reject missing read-only-image selection and disabled embedded-init selection
before campaign creation. The qualified math export remains untouched.

The [initial focused pass](../../plans/evidence/erts-file-image/initial-run-result.json)
remains separate with its console, build identities and exact changed input
snapshots. It exercised seventeen local cleanups before adding missing-provider
startup, provider-loss/snapshot and unsupported-callback controls. There were
no failed guest campaigns in this batch. The
[source-coverage ledger](../../plans/evidence/erts-file-image/source-coverage.json)
resolves every recorded input against matching repository sources or snapshots.
Console normalization is recorded in the
[capture ledger](../../plans/evidence/erts-file-image/capture-format.json).
Python syntax, source/evidence hashes, documentation links and Git whitespace
checks pass. No Rust changes are included.

Use the [execution guide](../../reference/erts-boot-probe.md) with
`--workload file` to reproduce this selection. The next integration step is
combining init, application/code services, headless output and release files in
the real kernel startup path. Full kernel/stdlib boot, general file/encoding
and error behavior, writable storage, code replacement/purge, heap growth and
GC failure qualification, multiple normal schedulers, periodic time refresh,
persistent/network logging sinks and coordinated native VM shutdown remain
open.
