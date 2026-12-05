# Official BEAM code server and immutable image — 2026-12-05

Native BEAM now starts the real upstream OTP code server through init and loads
**two previously unloaded modules** using public `code:load_file/1` and
`code:load_binary/3`. Thirty-two monitored workers execute both modules in eight
groups of four. The signed two-vCPU QEMU campaign passes **12 fixtures and three
negative controls**, including the C survivor after BEAM's deliberate abort.

This advances M5 from C-only module preloading to managed code-server loading.
It does not start the kernel application or provide a filesystem backend,
module replacement/purge, nonempty on-load callbacks or orderly VM shutdown.
The original fixed-heap failures remain part of the evidence below.

## Implementation and authority boundary

The `code` selection uses OTP 29.1.2 at
`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. Upstream `code` and `code_server`
are unmodified shipped bootstrap modules, checked against Git blobs
`dbda10de92727e172703c6532348670a721f6c58` and
`27371b6c0f55dc687e568443ec7b85334813b2f9`. The builder pins their filename,
binary, OS and common support modules too. It retains the existing
small-memory/process-exit selection and does not change the qualified native
SDK, common interpreter patch or original export.

The existing init patch supplies an authenticated embedded script to the real
parser, boot worker and script interpreter. Its kernelProcess command calls
`code_server:start_link(["/capsule",embedded])`. The probe confirms the actual
init-to-server link, named ETS ownership, embedded mode and code path. This
direct start bypasses `code:start_link/0`'s larger prerequisite-loading wrapper;
it is not full kernel startup.

The new [primitive-loader patch](../../../ports/erts/otp-29.1.2-embedded-loader-probe.patch)
adds an explicit read-only image backend to pinned `erl_prim_loader` source blob
`0c472fa9e30cccc74d9ca448d0355d1059389462`. It shares the upstream request
protocol and receive loop. An immutable map owns logical files; directory
entries and read-only metadata derive from that map. Names must be canonical
absolute ASCII paths of at most 256 characters. Admission limits the image to
64 entries and 1 MiB of logical content and rejects file/directory collisions
before process publication. The backend has no host-file, object-store, network,
write or archive fallback and no timer polling.

The builder compiles two payload modules separately, then embeds their bytes in
an image module covered by the signed ELF. Neither payload is a C preload, and
the guest verifies both are initially unloaded. The loader itself does not
verify signatures: its image authority comes from the signed capsule. Ordinary
in-VM `load_binary` remains a code API, not an external authentication boundary;
future external module acquisition still needs its own admission contract.

## Executed behavior and lifetime

Before publishing the loader, controls reject traversal, file/directory collision,
excessive logical content and excessive entry count. The successful loader
serves path setup, get/read, directory listing and exact misses. Oversize entries
share one small binary, avoiding an unrelated megabyte allocation. Other backend
requests, directory-cache modes and loader stop remain unqualified.

The observer retains the real boot worker until it has registered startup
interest. It then releases the script and requires startup notification and
normal boot-worker death. A two-second fixture watchdog bounds the subsequent
startup observation and loading/execution work; success stops and monitors it.
The original clock and host campaign deadlines are unchanged.

Public `code` APIs exercise:

- embedded mode, the image path and preloaded-module identity;
- an unloaded payload's location and object bytes;
- embedded `ensure_loaded` refusal, missing-module rejection and invalid module
  name rejection;
- `load_file` through the actual code server and primitive loader;
- `load_binary` for the second module, using real prepare/finish-loading BIFs;
- loaded-state queries, successful `ensure_loaded` and the final module catalog.

Each of 32 monitored workers calls both newly loaded modules. For inputs 1..32,
the first returns squares totaling **11440**; the second adds seven, totaling
**752**. The host checks every numeric result independently. At most four test
workers are live together; this is not a 32-concurrent-worker qualification.

Thirty-five actual process-local cleanup records cover those workers plus the
boot worker, empty on-load handler and watchdog. Init, primitive loader, code
server and its ETS/name metadata, loaded code and all native participants retain
domain lifetime. The existing [C18 owner-family row](../../reference/cleanup-recovery.md#receipt-coverage-map)
records this finite path. Startup, code publication and local cleanup markers
supply no native join, code purge, final process-structure refcount or physical
retirement receipt. Allocation and unsupported-operation rejection remain
terminal retention without replay.

## Preserved failures and changed qualification

Four preceding focused campaigns remain separate from the passing full run:

| Capture | Observation | Change or remaining limit |
| --- | --- | --- |
| [Image-allocation failure](../../plans/evidence/erts-code-server/allocation-failure-run-result.json) | Before image admission, the control's `binary:copy` requested 1048577 bytes; native allocation rejected with `type=223 size=1048577`. | The revised control shares a 16385-byte binary across 64 logical entries. The fixed heap was not enlarged. |
| [Script failure](../../plans/evidence/erts-code-server/script-failure-run-result.json) | Init terminated during boot with `undef`; the captured native terminal message truncates the MFA. | The preserved script called `code_server:start_link/2`; the actual API is `/1` with one list argument. The script now supplies the nested argument list. |
| [Subscription failure](../../plans/evidence/erts-code-server/subscription-failure-run-result.json) | Boot worker and empty on-load handler retired, but the observer stalled; the finite native clock later rejected as stale. | `init:wait_until_started/0` only receives a notification. The fixture omitted `notify_when_started/1`; it now subscribes before releasing the boot worker. The capture alone did not identify this missing subscription; source inspection supplied the account. |
| [Worker-allocation failure](../../plans/evidence/erts-code-server/worker-allocation-failure-run-result.json) | Both modules loaded successfully, then the 32-at-once worker fixture rejected an old-heap allocation: `type=194 size=54176`. | The final capsule omits unused supervisor/gen-server support and runs eight groups of four. This changes workload/memory qualification; it does not fix general heap growth. |

Each failure retains its console, build commands/result and exact differing
source snapshots under the corresponding prefix. The worker-allocation image
also has a byte-identical independent rebuild. The
[source-coverage ledger](../../plans/evidence/erts-code-server/source-coverage.json)
resolves every recorded repository input to its matching current source or
preserved snapshot. Failed campaigns launch no survivor. Later success does not
remove the fixed-heap or finite-clock limitations.

## Final campaign and reproducibility

The [passing result](../../plans/evidence/erts-code-server/run-result.json) and
[console](../../plans/evidence/erts-code-server/serial.txt) preserve exact signed
image, kernel, firmware, resource policy and launch identities. BEAM runs as
ASID 28 and ends with:

```text
{beam_code_phase,service_started}
{beam_code_phase,modules_loaded}
{beam_code_phase,execution_pass}
{knytos_beam_code,32,11440,752,loading_pass}
[erts] terminal exit code=-2 flush=0 initialized=1 message=
[log level=ERROR id=c.runtime] [c-runtime] abort
Aborting user address space 28
```

Acceptance also requires 32 exact numeric results, 35 unique local-cleanup PIDs,
structured `erts.boot`/`erts.runtime` output and the exact-ASID kernel abort.
The C survivor runs as ASID 29 and exits normally with zero remaining C
allocations. No deadline was extended to obtain the passing run.

| Artifact | SHA-256 |
| --- | --- |
| Final unsigned ELF, 3,337,360 bytes | `e53568c87c6654c3913ec6c7bbf3143ea7b414a20a89dcbfba620df39df05127` |
| Compiled code probe | `52567b8aa6181aed76588014962b9adc7e76e35b5300ca8309d10402decd5719` |
| Path-loaded payload | `72b90473da3f207115a9b13d251aab9b46ea100c2ed937ebb5489636d5fff35d` |
| Binary-loaded payload | `4c8d901a27626f1adacdfefe52808fb79dadc028255c3e94def6368379356c3a` |
| Rebuilt prior logger ELF | `98aa48319a17eacd86b3e521b7e5125325387db0efbc3be287b2e82ff8e4e725` |

Two fresh [builds](../../plans/evidence/erts-code-server/build-result.json) and
[reconstructions](../../plans/evidence/erts-code-server/rebuild-result.json)
produce identical final executable and module bytes. A final correction to the
loader state's type annotation includes the new backend and changes no executable
bytes; both builds reproduce the image executed by the campaign. Its original
[execution build manifest](../../plans/evidence/erts-code-server/run-build-result.json)
and pre-annotation patch remain in the evidence. The
[prior logger reconstruction](../../plans/evidence/erts-code-server/previous-logger-result.json)
reproduces its previously executed executable. Two
[manifest controls](../../plans/evidence/erts-code-server/manifest-controls.json)
reject missing image selection and disabled embedded init before campaign
creation. Console CRLF-to-LF normalization is recorded in the
[capture ledger](../../plans/evidence/erts-code-server/capture-format.json).
Python syntax, source/evidence hashes, documentation links and Git whitespace
checks pass. No Rust changes are included.

The [execution guide](../../reference/erts-boot-probe.md) gives commands and
current boundaries. Full kernel/stdlib boot still needs real file/console
services and native treatment of Unix-facing startup. External module admission,
replacement/purge, nonempty on-load and GC-failure cleanup, larger heap and
multi-scheduler workloads, periodic time refresh and coordinated native VM
shutdown remain open. M5 is still in progress.
