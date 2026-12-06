# M5 native worker capacity for the ERTS cohort

The native C profile admits startup plus at most seven workers. This supplies
enough bounded participant storage for the selected four-managed/two-unmanaged
ERTS profile, without registering managed participants or starting schedulers.
The existing `--native-late-startup` qualification includes this prerequisite.

## Admission and ownership

The loader maps eight private CQ rings, IDs 1 through 8, in addition to CQ zero.
Startup uses private CQ one; worker slot `n` uses private CQ `n+1`. The loader's
existing image-page calculation, reserved-address check, fallible mapping and
per-queue metadata/storage admission all use the same bound. Four additional
image pages (16 KiB) and four additional admitted queue records/storage bundles
are required per loaded domain. They retain their original principal and
accounting through the existing domain cleanup. No quota or backing ceiling
increases, alternate publication path or release contract is introduced.

The C runtime bounds slots by the trusted launch's actual private CQ count,
minus startup's queue, and its seven-worker static limit. The new
`knytos_thread_slot_capacity()` reports that storage bound; it reserves no
kernel thread or stack. Kernel submission remains fallible. The ethread
adapter, TSD values, errno cells, names, event allocator guards, reader owners
and synchronization waiter bitmaps cover all eight participants. A compile-time
assertion prevents enlarging the Rust participant count beyond the byte bitmap.

Each accepted worker retains its existing `ThreadHandle`, generation, callback
and argument borrow through exact join. Neither return nor a wake frees its
slot. A rejected observation keeps the same ethread record and its borrowed
result/name; a later successful join may finish that observation. A rejected
unstarted submission clears only its unaccepted preparation. Failure after
native acceptance retains the containing cohort through terminal domain abort.
No detached background reaper or physical-retirement authority is added.

## Optional expansion beyond two normal schedulers

The integrated VM currently supports one or two normal schedulers. Four normal
schedulers are an **unimplemented, need-driven extension**, not an M5 acceptance
requirement. A four-logical-processor host/guest does not change the selected
profile or place additional normal schedulers on its spare processors.

With the current cohort, normal schedulers account for `N` participants and
dirty CPU, dirty I/O, auxiliary, dispatcher and startup/poller account for five
more. Thus two normal schedulers use seven slots, while four would need nine.
The present compile-time capacity and signed qualification admit eight. Although
three would fit that arithmetic bound, no three-scheduler profile is implemented;
the builder deliberately accepts only one or two.

Revisit this extension when applications need more normal scheduler parallelism.
Before enabling it:

1. Select an explicit bounded participant capacity and provision the corresponding
   loader private CQs, mapping/storage admission and image/reserved-range checks.
   Keep startup as the sole CQ-zero reactor. Review stack, heap and artifact
   headroom, and admit at least nine native threads for the four-scheduler cohort.
2. Expand the C runtime roster/trampolines and participant-local CQ, TSD, errno,
   event and adapter storage together. Widen every synchronization waiter bitmap
   and its bit operations beyond eight participants; changing a thread limit or
   removing the existing compile-time assertion is insufficient.
3. Update the fixed scheduler selection coherently: CLI/build metadata, allocator
   guards, run queues, thread-progress counts, reader/counter groups and explicit
   LP placement. Require enough guest logical processors and keep signed admission
   distinct from compiled storage capacity. Preserve the existing owners,
   original sponsorship and exact-join/domain-retirement contracts.
4. Qualify new highest-slot admission/wakeup, rejection without output mutation,
   stale generations and reuse after exact join. Run four-normal-scheduler native
   workloads with authoritative LP observations, shared ETS/messages/GC and
   bounded failure/replacement controls. Retain one- and two-scheduler regressions;
   a successful four-vCPU boot alone is not four-scheduler qualification.

See the [current execution limit](../reference/erts-boot-probe.md#two-normal-schedulers).
No capacity, placement or runtime behavior is changed by this follow-up note.

## Acceptance

- Fresh native cross-configuration and strict common/fixture compilation;
  retained capacity API linkage alongside the actual common startup helpers.
- Kernel regression boot: last-private-CQ ELF overlap rejection, aggregate
  image accounting, partial launch rollback and successful loaded-domain
  cleanup through the existing loader admission tests.
- Seven concurrently accepted workers after real common late startup, all
  eight TSEs, broadcast through the highest waiter bit, separate errno/TSD,
  highest-slot event wake and original allocator cleanup.
- Keep a borrowed worker TSE through producer return; a separate caller-owned
  gate ends that borrow before exit. Retain payloads through exact joins.
- Reject full admission without output mutation. Reuse the highest slot only
  after exact join; reject its stale generation and verify new errno/TSD state.
- Real high-slot kernel submission rejection, injected C-boundary join
  observation rejection, and accepted high-slot event preparation failure.
  The injected observation case qualifies the enclosing ethread owner, not a
  new native handle, kernel waiter-admission or physical-cleanup proof.
- Expand standalone thread/detached fixtures to fill all seven slots. Keep
  the complete native cohort in one guest, with disk headroom selected before
  launch and the existing clock policy and observation deadlines.

The new success record uses checked INFO `erts.startup.workers`. Independent
log capture and sinks remain in [the logging plan](userspace-logging.md).
Platform hooks, real managed participants, time supervision/refresh, managed
I/O, full VM/BEAM startup and coordinated runtime shutdown remain open.
