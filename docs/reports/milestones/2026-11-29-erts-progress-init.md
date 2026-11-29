# Common thread-progress and thread-queue startup

2026-11-29, based on `d58ba246` plus the identities in the
[manifest](../../plans/evidence/erts-progress-init/summary.json).

The unfiltered native SMP campaign passes **152 signed fixtures and three
negative controls**. Read-only disk inspection verifies all **179 payloads**,
disjoint allocations and the exact reachable bitmap on the existing explicit
48 MiB disk, leaving **19677 free blocks**. Strict compilation, seventeen
provider omissions, 95 runtime/C ABI host tests and four serial-observation
tests pass.

The native helper now executes actual `erts_thr_progress_init`,
`erts_thr_q_init` and `erts_init_utils` after the qualified allocator/errno and
check-I/O helpers. It constructs real common startup state and exercises
balanced unmanaged references on native threads. Managed participant execution,
active queues, reclamation, finite supervisor deadlines and full VM/BEAM boot
remain open. The native `erl_start` continuation is still guarded.

## Profile and complete owner

The reviewed profile reserves four managed slots: one scheduler, one auxiliary
thread, one message dispatcher and one poller. Two dirty schedulers account for
two unmanaged slots; the async pool is disabled. Those are the same counts as
the actual early-startup expression for this profile. Reserved slots are not
registered participants or spawned threads. The C runtime currently supports
startup plus three workers. Running the six-slot ERTS profile requires a
separately qualified capacity change.

Startup identity, completed allocator/errno and I/O publication, exact bounded
counts and an unused attempt fence precede layout arithmetic or mutation.
Unbounded counts reject before signed multiplication or allocation. The fence
is set before the statusless permanent allocation. Actual upstream code builds
its aligned internal data, callback arrays, progress cells, managed wakeup
arrays and unmanaged wakeup bitmaps. Release/acquire publication makes that
complete core available before native worker borrows.

The actual queue constructor then initializes its scheduler-preferred element
allocator through `erts_sspa_create` and real global allocation. Its independent
phase fence precedes preparation, retaining the completed progress core on a
later failure. The actual utility entry point also executes; its optimized
non-debug body is empty. Generated emulator Make builds `erl_thr_queue.o`,
which is already a common emulator object. No duplicate OS implementation or
substitute allocator supplies these functions.

The common core, preallocation and prior I/O owner remain in the existing
runtime-lifetime graph backed by the owned C heap. Failure retains the complete
accepted prefix through one bounded report and domain abort, without mutex
destruction, finalizers or initialization replay. Where I/O has initialized,
an accepted timer remains retained in its Rust backend. The missing-I/O
prerequisite control has no timer to retain. Normal C exit follows exact worker
joins and explicit terminal I/O close before plain heap disposal. No new
capability representation, cleanup family or ABI version is introduced.

## References and registration boundary

The normal probe holds two nested worker delay references concurrently with
one startup delay reference. Actual common atomics report three references;
startup releases its reference while the worker's two remain. The worker then
releases each handle once and returns, and main performs an exact join. The
post-join snapshot matches the initialized snapshot, including zero reference
counts and unchanged global current progress. Future progress remains unreached.

These internal ERTS handles select reference banks. Equal integer indexes do
not merge independent references or authorize early release. No managed thread
is registered and no synthetic scheduler record or callback is installed.
Managed and registered-unmanaged publication reject before TSD, callbacks,
counters or registration-barrier state changes. Their actual participant and
waiting lifetimes remain separate integration work.

The startup snapshot is a diagnostic of actual common state. Zero counts,
empty wakeup requests, balanced unmanaged references and exact native joins do
not establish a managed grace period or authorize queue/carrier reclamation.
Worker gates make this particular reference-count experiment stable; arbitrary
concurrent snapshots are only atomic samples. No active thread queue is created
or drained in this qualification.

## Executed probes

| Case | Contract exercised |
| --- | --- |
| 217 | Real constructors and four/two reserved slots; no registered participants; nested worker/startup delays, exact join, unchanged current progress and terminal I/O close |
| 218 | Repeated composed initialization rejects without mutating the accepted graph |
| 219 | Worker initialization rejects before startup-owned state access; main captures the prefix after worker setup and before releasing its gate |
| 220 | `INT_MAX` counts reject before layout arithmetic or allocation |
| 221 | Injected roster allocation-provider failure retains the attempt fence and preceding I/O owner |
| 222 | Injected queue allocation-provider failure retains the completed progress core and queue attempt fence |
| 223 | Missing check-I/O prerequisite rejects before progress preparation |
| 224 | Managed registration rejects before participant publication |
| 225 | Registered-unmanaged publication rejects before participant publication |
| 226 | Repeated queue construction rejects without replacing its preallocation |

Cases 221/222 inject the statusless permanent provider's failure contract by
calling the actual `erts_alloc_enomem` boundary before accepting new backing.
They test real bounded allocator-fatal reporting and retention, not actual heap
exhaustion, kernel mapping rejection or carrier failure. Original C block
counts, snapshots, accepted timer metadata and absent destructor/finalizer calls
witness the retained prefix. They are not physical-retirement receipts.

All **21 focused signed fixtures and three negative controls** pass. All
**18 C ABI** and **77 runtime** host tests pass, together with four complete
serial-record observation tests. Whole common progress/queue strict compilation
and C11 fixture compilation with extra warnings treated as errors pass.
Nonnative source preservation passes. Four new provider omissions reject
missing queue, progress, bootstrap and check-I/O providers; the preceding nine
global allocator and four check-I/O controls remain checked by the full export.
The unwrapped consumer has no unresolved strong import, allowing only the
pre-existing optional weak entropy probe.

The full unfiltered campaign then passes all 152 fixtures with the same three
controls. Case 217 reports `released_blocks=169 remaining_blocks=0
heap_peak=674201 sampled_stack=1056`. These are C heap-disposal and sampled
usage witnesses, not a maximum stack bound or physical-retirement proof.
Payload hashes, allocation disjointness and the exact reachable bitmap verify
for all 179 persisted objects, with 19677 free 512-byte blocks. Workspace
formatting, Python compilation and whitespace checks pass.

The success probe emits INFO `erts.startup.progress` using the existing checked
C logger. Existing kernel LP/ASID/timestamp framing and `c.runtime` exit/abort
records remain in the common console. Constructor and unsupported-registration
failures retain their bounded emergency path. No log capture, subscription,
file sink or network export is added; see the
[logging plan](../../plans/userspace-logging.md).

## Development capture and reproduction

The first strict prototype compile rejected a missing `erl_check_io.h` include
for `erts_no_poll_threads`. The original diagnostic, command, patch and parent
source/header identities are retained separately in the evidence directory.
The prototype source can be reconstructed from that patch and the preceding
qualified export; no temporary source path is needed as durable evidence.
Adding the actual declaring header fixes the failure without suppressing a
warning or providing another symbol. No guest ran that prototype. Review also
corrected an unexecuted fixture expectation to the existing diagnostic prefix
`[erts] allocation fatal`; both focused and full builds use that final fixture.

The successful export used for the focused run has unchanged final input
identities and is used directly for the full campaign. Its directory name
contains `development`; the recorded hashes identify the qualified immutable
inputs. No source change, extra export, split cohort, deadline increase or
capacity default change separates the two runs.

Use the full configure chain in the
[check-I/O report](2026-11-29-erts-check-io.md#reproduction-and-artifacts), adding
`--native-progress-init` after `--native-check-io`. It requires that prerequisite
before output creation. Keep the 5000 ms sample-age policy, and use fresh output:

```sh
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/erts-progress-init --smp 2 \
  --resource-policy crates/catten/src/resource_policy/deployment_campaign_256.rs \
  --disk-size-mib 48 --otp-source /path/to/otp-29.1.2 \
  --picolibc-source /path/to/picolibc --output /fresh/erts-progress-init-run
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/erts-progress-init-run/disk.img --output /fresh/disk-inspection.json
```

The runner builds bundled AArch64 services and checks executable assembly
sections. It retains the original boot/case deadlines and uses the existing
explicit 48 MiB disk and reviewed 256-slot campaign policy. Default capacities
and v4 extent rules remain unchanged.

The [configure result](../../plans/evidence/erts-progress-init/configure-result.json),
[constructor qualification](../../plans/evidence/erts-progress-init/progress-init-result.json),
[commands](../../plans/evidence/erts-progress-init/commands.json) and
[guest result](../../plans/evidence/erts-progress-init/guest-result.json) retain
artifact identities and diagnostics. Build manifests identify pre-signing ELFs;
the guest result identifies executed signed images. The manifest records both.

Next work must supply the remaining CPU-topology/late-thread startup, qualify
capacity for real participants and retain their callback/waiting ownership,
then integrate the actual time supervisor and managed I/O path. Constructed
progress state alone does not close any of those execution gates.
