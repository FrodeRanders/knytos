# M5 native late startup on common topology and allocator callbacks

Select `--native-late-startup` after `--native-progress-init`. The explicit
helper advances the qualified allocator/errno, check-I/O and progress graph
through actual common CPU early selection, flexible-counter group setup,
late thread initialization, errno lock publication and microstate early setup.
The native `erl_start` continuation remains guarded.

## Configuration and ownership

Retain the actual maximum reader/counter group values captured by common CPU
pre-initialization. Pass those values into the unchanged CPU fallback body;
do not invent a processor count from QEMU settings or the one-scheduler policy.
CPU discovery, topology and quota remain unsupported. The common fallback
selects one main-thread hint, zero reader groups and one counter group. Counter
setup consequently uses two slots; these are not a CPU count or thread grant.

Each constructor checks startup identity, its prerequisites and once-only
phase before mutation. The composed owner fences the entire attempt before
CPU selection and publishes readiness with release/acquire only after its
last constructor. Invalid profiles reject before common layout/output writes.
Partial construction retains the complete accepted runtime-lifetime graph,
including I/O custody, event backing, locks and runtime-local TSD registration.
Terminal failure reports once and aborts without finalizers, cleanup replay or
replacing a prepared lock/key.

Restore the actual upstream standard, short-lived and long-lived ethread
allocator callback functions in common `erl_init.c`. Their complete triplets
use the real global allocator's fallible interfaces. Supply them through the
actual `erts_thr_late_init` call with the common selected hints. Native event
preparation retains its original allocator tuple through rollback and TSD
context lifetime. A rejected event constructor releases only its unaccepted
temporary context/node; the containing startup graph remains retained.

Prepare the actual errno lookup lock and publish worker lookup. With the
selected disabled-by-default microstate profile, execute the real microstate
early constructor: zero its enabled flag, create its list rwmutex and create
its runtime-lifetime TSD key. A key rejection retains the prepared rwmutex.
This does not initialize accounting atoms, thread state or statistics, and
does not add a CPU-runtime accounting provider.

The startup snapshot is a diagnostic of phases, actual captured limits,
selected hints, unsupported CPU results and microstate preparation. It grants
no release, retry, placement or physical-retirement authority. The [capacity prerequisite](erlang-m5-worker-capacity.md)
supplies eight native slots for the six-slot ERTS profile. No managed participant or scheduler record is synthesized.

## Acceptance

- Compile whole common initialization, CPU topology, flexible-counter and
  microstate sources under strict warnings. Compile the C fixture with extra
  warnings treated as errors. Preserve nonnative common behavior.
- Build new common objects through generated emulator Make rules, retain
  unwrapped constructor references, and reject missing counter, microstate,
  CPU and progress providers with no unresolved strong import.
- Execute the real constructor sequence and verify unknown CPU discovery,
  actual common fallback outputs, all three complete allocator triplets,
  cached startup thread event, errno publication and disabled accounting.
- Exercise allocate/resize/free and rejected resize through each real callback
  family. Verify original logical payload and allocator usage on rejection.
  Use checked-size rejection for all three families and bounded injected SBC
  provider rejection for the standard family. Preserve long-lived allocation's
  actual disabled-SBC policy rather than imposing a uniform threshold.
  Keep observations outside allocator guards; do not replace global tables.
- Borrow a worker's real TSE through producer completion, a separate gate and
  exact join. Retain caller-owned callback payload until join; verify native
  TSD event cleanup through the captured allocator. Busy clear must preserve
  the cached owner until its borrow ends.
- Exercise repeated/worker initialization, invalid CPU profile, actual native
  event-preparation rollback, errno/microstate lock rejection, microstate TSD
  rejection, missing progress prerequisite and repeated microstate setup.
  Keep provider injection distinct from real mapping/heap exhaustion.
- Run the complete native SMP cohort on the existing explicit 48 MiB disk and
  256-slot campaign profile. Keep the 5000 ms clock policy and original
  observation deadlines; verify every payload and the exact allocation bitmap.

Normal C shutdown follows exact worker joins, ended TSE borrows, thread-event
cleanup and explicit I/O close before plain heap disposal. No active queue,
managed grace period, CPU binding or physical-domain cleanup is qualified.
Remaining platform startup, managed participants, initialized time
supervision/refresh, managed I/O and full VM/BEAM boot stay separate gates.

The success probe uses INFO `erts.startup.late` through the existing checked C
logging front end. Capture, per-source storage and network export remain in
the [logging plan](userspace-logging.md).
