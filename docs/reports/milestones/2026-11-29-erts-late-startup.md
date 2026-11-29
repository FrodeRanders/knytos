# Common CPU fallback and native late thread startup

2026-11-29, based on `7141aa1e` plus the source and artifact identities in the
[manifest](../../plans/evidence/erts-late-startup/summary.json).

The unfiltered native SMP campaign passes **162 signed fixtures and three
negative controls**. All **189 persisted payloads**, disjoint allocations and
the exact reachable bitmap verify on the existing explicit 48 MiB disk,
leaving **11536 free blocks**. Strict compilation, twenty-one provider omissions,
95 runtime/C ABI host tests and four serial-observation tests pass. Original
failed fixture runs remain separate from the passing qualification.

The explicit native helper now executes actual common CPU early selection,
flexible-counter setup, late thread initialization, errno lock publication and
microstate early synchronization after the allocator/I/O/progress helpers.
CPU discovery stays unsupported. The native `erl_start` continuation is still
guarded; full VM/BEAM execution, real managed participants and initialized time
supervision remain open.

## Actual common configuration and callbacks

The allocator prefix now retains the reader/counter group maxima returned by
actual CPU pre-initialization. Late setup passes those captured values into
the real common topology fallback. Unsupported configured/online/available/
quota results remain negative and the topology remains empty. The common
body selects one main-thread hint, zero reader groups and one counter group;
counter setup consequently selects two slots. None of these values advertises
a discovered CPU count, binding, scheduler admission or physical topology.
Later topology-lock/map setup and CPU binding are not executed.

The stage restores the nine upstream standard, short-lived and long-lived
ethread allocation callback functions in common `erl_init.c`. Their complete
triplets call the real global allocator's fallible interfaces. The helper
passes them into the actual late-thread entry point with the common selected
hints. No replacement allocator table or fake thread-library provider is used.

Native thread-event preparation copies the complete tuple before publication.
Its temporary context/node owner uses that tuple on failure. Accepted startup
and worker TSE contexts retain it until explicit clear or native TSD destruction
outside the roster/TSD guards. The actual errno lookup lock then publishes
worker lookup. The selected microstate profile is disabled by default, but
its real early constructor still creates a list rwmutex and runtime-lifetime
TSD key. Accounting atoms and per-thread statistics remain uninitialized;
this step supplies no CPU-runtime accounting provider.

## Lifetime and terminal boundaries

Startup and per-constructor phase guards precede mutations. The composed
attempt fence precedes CPU selection; final release/acquire publication follows
microstate key preparation. Invalid profiles reject before common output or
layout writes. Reentry cannot replace a callback tuple, lock or TSD key.

Late event-preparation failure rolls back only unaccepted temporary context and
node storage through the actual captured allocator. The preceding runtime
graph and accepted timer remain retained. A microstate key rejection retains
its already prepared rwmutex and the preceding errno lock/startup event.
Other terminal failures likewise report once and abort the complete domain,
without finalizers, prior-lock destruction or initialization replay.

The normal probe borrows the worker's actual TSE while a separate gate keeps
its owner alive until main's producer call has returned. The gate itself
remains main-owned through exact join. A caller-owned long-lived payload also
stays allocated through that join. Worker TSD cleanup returns standard-allocator
logical usage to its pre-worker value. Main ends its own TSE borrow before
clear; busy clear preserves the original owner. Explicit I/O close precedes
ordinary C heap disposal.

Snapshots, logical usage, exact joins and zero final C blocks are observations
within this profile. They do not authorize physical release, managed grace
periods or arbitrary caller/IRQ cleanup. The C runtime still supports startup
plus three workers; the six-slot ERTS profile needs a capacity change before
its full participant cohort can run.

## Executed probes

| Case | Contract exercised |
| --- | --- |
| 227 | Real constructor sequence and unsupported CPU results; actual selected hints; all three callback triplets; rejected resize retention; startup/worker TSE ownership, producer handoff, exact join and terminal close |
| 228 | Repeated composed startup rejects before mutation |
| 229 | Worker startup rejects while retaining its borrowed TSE and caller-owned payload; exact-domain abort observed |
| 230 | Invalid scheduler count rejects inside the actual CPU constructor before output or layout writes |
| 231 | Wrapped native event constructor rejects after real callback allocations; temporary context/node roll back, original logical usage returns and the containing prefix stays retained |
| 232 | Errno lock preparation rejects after accepting the startup TSE |
| 233 | Microstate lock preparation rejects while retaining the preceding errno lock |
| 234 | Microstate TSD-key preparation rejects while retaining both prepared locks |
| 235 | Missing progress prerequisite rejects before CPU/late setup |
| 236 | Repeated microstate preparation rejects without replacing its lock/key |

Each allocator family executes actual allocate/resize/free and checked-size
resize rejection with its original payload and logical usage preserved.
The standard family additionally exercises a bounded single-block allocation
and an injected system-backing resize rejection before a successful resize.
The long-lived allocator retains its actual policy of disabling single-block
carriers. Event, lock, key and backing failures are preacceptance provider
injections; they are not kernel mapping or heap-exhaustion injections.

Whole initialization, CPU, counter and microstate sources compile under strict
warnings. The fixture compiles as C11 with extra warnings treated as errors.
Nonnative source preservation passes. An unwrapped consumer retains actual
constructor references; four new omissions reject missing counter, microstate,
CPU and progress providers. The preceding nine global allocator, four check-I/O
and four progress controls remain checked. No unresolved strong import is
permitted; the existing optional weak entropy probe remains allowed.

The final focused campaign passes **21 signed fixtures and three negative
controls**, including all ten new cases. All **18 C ABI** and **77 runtime**
host tests pass, along with four complete serial-record observation tests.
The full unfiltered campaign then passes all 162 fixtures with the same three
controls. Case 227 reports `released_blocks=168 remaining_blocks=0
heap_peak=3827661 sampled_stack=896`. Those are C heap-disposal and sampled usage
witnesses, not maximum stack or physical-retirement bounds. Inspection verifies
all 189 payload hashes, allocation disjointness and the exact reachable bitmap,
with 11536 free 512-byte blocks. Workspace formatting, Python compilation and
whitespace checks pass.

The success record uses INFO `erts.startup.late` through the existing checked
C logging front end. Kernel LP/ASID/timestamp framing and `c.runtime` exit/abort
records remain available. Terminal failure retains the bounded emergency path.
No capture, filtered stream, file sink or network export is added; see the
[logging plan](../../plans/userspace-logging.md).

## Original failure and corrected qualification

The first strict fixture prototype attempted to inspect the opaque allocator
type without selecting its internal definition. Its original source, command
and compiler diagnostic remain in the evidence directory. The test now selects
the actual `GET_ERL_ALLOC_UTIL_IMPL` definition for its read-only metadata
borrow; no production type or warning policy changed. No guest ran that
prototype.

The first focused guest completed startup, then case 227 aborted at the
fixture's assertion `allocator(type)->sbc_threshold<=1024*1024`. That assertion
incorrectly required every allocator family to have a small single-block
threshold. The actual common long-lived defaults disable single-block carriers
using a maximal threshold. Its intended policy is distinct from the standard
allocator's policy; no port failure is inferred from this assertion.

The original fixture, runner, build manifest, serial, QEMU output, failed result,
stdout and artifact identities are retained separately. The runner completed
its ten base observations, then retained the original 60-second missing-success
deadline and reported the failure. The failed probe is not relabelled as a
passing constructor campaign.

The corrected fixture checks size-overflow rejection for every family and
uses the standard family for bounded backing-realloc fault injection. It
preserves the actual long-lived policy and does not increase heap/disk grants,
change allocator configuration, split the full cohort or extend a deadline.
A fresh export records matching final source hashes for both the corrected
focused repeat and the full campaign. Production startup code is unchanged
between the failed and corrected guest probes.

The first corrected focused repeat passed cases 227–230, including normal
callback/worker execution, then case 231's fixture rejected the deliberately
bounded function name in its expected allocation-failure diagnostic. Actual
startup-event rollback and retained-prefix checks had already passed. The
native report contained `function=complete initialization of thread librar...
error=12`; the fixture had expected the full untruncated name. Its original
source, runner, result, serial, stdout, configure record and build manifests
remain separately under `failed-diagnostic-*`. The original 60-second
missing-success deadline is retained. The final fixture checks that exact
bounded name and error value; neither the emergency formatter nor its limit
was changed. Another fresh export records the final fixture identity.

## Reproduction and evidence

Use the full configure chain from the
[progress report](2026-11-29-erts-progress-init.md#development-capture-and-reproduction),
adding `--native-late-startup` after `--native-progress-init`. Keep the 5000 ms
sample-age policy and fresh output:

```sh
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/erts-late-startup --smp 2 \
  --resource-policy crates/catten/src/resource_policy/deployment_campaign_256.rs \
  --disk-size-mib 48 --otp-source /path/to/otp-29.1.2 \
  --picolibc-source /path/to/picolibc --output /fresh/erts-late-startup-run
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/erts-late-startup-run/disk.img --output /fresh/disk-inspection.json
```

The runner invokes the bundled AArch64 builder and assembly-section checks.
Default capacities and ABI versions remain unchanged. The existing 48 MiB disk
and reviewed 256-slot campaign policy are selected before the full campaign.

The [configure result](../../plans/evidence/erts-late-startup/configure-result.json),
[late-startup qualification](../../plans/evidence/erts-late-startup/late-startup-result.json),
[commands](../../plans/evidence/erts-late-startup/commands.json) and
[guest result](../../plans/evidence/erts-late-startup/guest-result.json) retain
source identities, strict/provider controls and execution evidence. Build
manifests identify pre-signing ELFs; executed image hashes identify signed
images. Both are recorded explicitly in the manifest.

Next work includes remaining platform startup hooks, native thread capacity,
real managed participants/callback lifetimes and time-supervisor integration.
This constructor prefix does not complete full emulator startup or coordinated
shutdown.
