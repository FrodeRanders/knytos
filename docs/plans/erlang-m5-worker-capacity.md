# M5 native worker capacity for the ERTS cohort

The native C profile admits startup plus at most seven workers. The original
`--native-late-startup` component qualification supplied this storage without
starting schedulers. The integrated VM now runs the fixed one- or two-normal-
scheduler profiles described in the [execution contract](../reference/erts-boot-probe.md).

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

### Preferred configuration flow

The intended extension is **hardware-derived initial configuration**, not a new
hard-coded four-scheduler product profile:

```text
Discovered usable RAM, logical processors and CPU features
    -> trusted effective node configuration and resource reserves
    -> admitted initial resource profile for each BEAM instance
    -> VM starts with that profile for its lifetime
```

Increasing a running BEAM VM's scheduler population, participant arrays or heap
capacity is outside this work. Physical heap/stack pages can still be committed
on demand inside the selected launch limits. A later VM generation can receive
a different initial profile; that does not resize its predecessor.

At node boot, derive the effective configuration in dependency order: validate
RAM/LP counts before their pools/per-LP factories allocate, and finalize common
CPU features before userspace launch. Retain explicit ceilings and minimum
progress reserves. CPU count means usable
logical processors, including the distinction from physical cores/SMT, rather
than an administrator-entered guess. A larger machine should normally enable a
larger initial profile without source edits for each machine size.

Before each VM launch, choose its initial normal/dirty scheduler counts, placement,
participant capacity, queues and memory allowance from that node configuration
and actual remaining admission. Leave resources for kernel/platform services,
other applications and retained generations. Multiple VMs cannot each assume
ownership of the entire node. Node defaults supply the initial choice; explicit
application requirements and signed thread/stack limits constrain it. Capture
the effective profile once and use it throughout native/ERTS construction.

Automatic sizing is planned, not a current CLI mode. The present builder still
accepts only 1 or 2. Generalizing its constructor guards and captured metadata is
required before it can consume a hardware-derived count. Boot-resource policy
installation also remains [separate planned work](../guides/configuration.md#toward-boot-resources).

### Capacity relationships and source inventory

Let `N` be normal schedulers, `Dcpu`/`Dio` dirty schedulers, and keep one auxiliary,
one dispatcher and one startup/poller. Live participants then require
`P = N + Dcpu + Dio + 3`. The current `Dcpu = Dio = 1` gives `P = N + 5`.
If a later policy also scales dirty schedulers, recompute `P`; nine is only the
four-normal-scheduler example with today's helpers. Participant count can exceed
LP count because helper threads share processors.

Structural capacity must cover `P`, private queues must cover the selected
participant slots, and signed thread admission must cover actual live threads.
An initial bounded expansion may retain arrays sized to a larger compiled ceiling.
The preferred generalized design prepares admitted, stable per-instance storage
for the selected profile before publishing workers, within a hard safety ceiling.
It does not reallocate arrays behind live threads, waiters or borrowed contexts.

| Area and current sources | Required review/change |
| --- | --- |
| [Boot LP discovery](../../crates/catten/src/cpu/multiprocessor/startup.rs), [scheduler LP tracking](../../crates/catten/src/cpu/scheduler/system_scheduler/mod.rs), [CPU feature reporting](../../crates/catten/src/cpu/execution_target.rs) | Distinguish machine LP availability from VM allocation. The tracking bound and feature-report array currently cover 256 LPs; four needs no increase to that bound. This is not qualification of 256-LP hardware. Larger changes must cover topology, timers/interrupts, reaper/deferred/TLB state and feature intersection as well as arrays. |
| [Node policy](../../crates/catten/src/resource_policy.rs), [defaults](../../crates/catten/src/resource_policy/defaults.rs), [ERTS campaign policy](../../crates/catten/src/resource_policy/erts_kernel.rs) | Derive the effective node budgets from usable RAM/LPs under trusted ceilings; preserve ordinary/trusted reserves, per-principal limits and independent count/byte admission. Capacity telemetry informs selection but does not reserve resources. |
| [Loader private queues](../../crates/catten/src/service/loader.rs), [bootstrap fields](../../crates/catten/src/service/bootstrap.rs), [runtime launch view](../../crates/knytos-rt/src/config.rs) | `SHARD_CQ_COUNT` is currently 8 per loaded domain. Select/provision a consistent effective count, validate its mapped range and image-page accounting, and publish the exact admitted count. CQ zero remains the sole startup reactor. |
| [Rust C worker roster](../../crates/knytos-cabi/src/workers.rs), [C SDK limit](../../ports/libc/include/knytos.h), [ethread records](../../ports/erts/ethr_thread.c) | Coordinate `MAX_WORKERS = 7`, `PARTICIPANT_COUNT = 8`, `KNYTOS_THREAD_SLOT_LIMIT = 7`, worker trampolines, generations, names and adapter records. The private SMP creation hook currently rejects processor IDs above 1; generalize it with validated placement. |
| [Mutex/condition state](../../crates/knytos-cabi/src/sync.rs), [rwlocks](../../crates/knytos-cabi/src/sync/rwlock.rs), [errno](../../crates/knytos-cabi/src/sync/libc.rs), [TSD](../../crates/knytos-cabi/src/tsd.rs) | Replace the eight-bit waiter representation and every shift/scan/wake signature coherently when exceeding eight participants. Size reader-owner, errno and each key's participant-value array for the selected profile. Keep the guard against undersized bitmaps. |
| [Thread-specific events](../../ports/erts/ethr_ts_event.c), [event limits](../../ports/erts/ethr_ts_event.h) | Resize participant allocator guards and review the separate 16-event pool, temporary-event peaks and callback/context ownership. TSD key count and exit-handler count are different limits; do not multiply every constant by LP count. |
| [Native builder](../../ports/erts/build-boot-probe.py), [two-scheduler patch](../../ports/erts/otp-29.1.2-two-schedulers.patch), [staged provider build](../../ports/erts/README.md) | Generalize coherent scheduler selection across early allocator guards, run queues, thread progress, reader/counter groups, microstate storage and explicit placement. Regenerate/qualify the SDK and staged providers together; do not edit an immutable qualified export or bypass identity checks. |
| [Launch limits/layout](../../crates/knytos-launch/src/lib.rs), [supervisor](../../crates/catten/src/service/supervisor.rs), [qualification runner](../../ports/libc/run-tests.py) | The runner currently signs eight native threads and 64 stack pages per thread. Kernel hard limits are 64 threads/domain and 64 stack pages/thread; a nine-participant cohort fits the former but needs a larger signed thread allowance than the current eight. Review stack VA slots and admission before expanding a hard limit. |

### Memory and metadata budget

The current [memory policy](../reference/resource-policy.md) already derives
kernel-heap reserve and several backing pools from usable RAM. Domain heap
capacity is chosen at launch from trusted bounds and previous principal peaks;
heap and user-stack frames commit on demand. The dedicated ERTS campaign fixes
both heap floor and per-domain heap backing ceiling at 4096 pages (16 MiB), so
it does not automatically grant a larger BEAM heap on a larger machine.

Hardware-derived node policy should supply suitable initial heap defaults and
allowances, including room for the VM, application and anticipated concurrency.
There is no required linear multiplier from LP count to heap bytes. Measure the
created cohort, scheduler queues, thread-progress/counter groups, allocator
carriers, Erlang heaps, binary/ETS data and workload peaks. Keep native user/kernel
stacks, page tables and queue/observer metadata separate from the C/ERTS heap
budget. Use [existing observations](../reference/observability.md) and qualified
allocation counters; do not assume every upstream memory-introspection API is
available in this experimental port.

| Dimension | Sizing rule / example |
| --- | --- |
| Native user stacks | At the current 64-page limit, each thread has a 256-KiB maximum. Seven live participants give 1.75 MiB of stack budgets; nine give 2.25 MiB, an extra 512 KiB. These are budget calculations, not measured mapped frames. Allow separately for kernel stacks, metadata and any spare admitted threads. |
| Heap capacity vs backing | Increasing native arrays/counters may require a larger selected heap, but more free RAM or a larger thread limit alone changes neither heap capacity nor structural bounds. Heap policy and actual frame/principal admission must both permit the profile. There is currently no signed per-deployment heap field; a per-VM heap allowance needs a trusted launch-policy contract. |
| Heap virtual layout | [Launch layout](../../crates/knytos-launch/src/lib.rs) supports an extended contiguous window up to 64 MiB. Going beyond 16 MiB can use that existing window under a revised policy/runtime qualification; going beyond 64 MiB needs a layout/loader/SDK change and overlap tests. More RAM does not waive this bound. |
| Private CQ ring pages | With `Q` private queues, ring pages alone add `(Q - 8) * 4096` bytes over today's mapping, per loaded domain. Nine queues add 4 KiB; sixteen add 32 KiB. Also fund each queue's registry/backlog/storage bytes, page tables and original image charge. Static/BSS growth can increase loaded image pages even when ELF file bytes barely change. |
| Node queue counts | For `D` loaded domains, the loader needs at least `D * (Q + 1)` queues including each default CQ, plus other/retained work. The current ERTS campaign's 256-domain example needs 2304 queues at `Q=8`, 2560 at `Q=9`, or 4352 at `Q=16`. Its ordinary/total queue slots are 3072/4096, so the last example requires larger count budgets. Byte and per-domain budgets need separate calculation even when counts fit. |
| Node RAM and progress | Sum actual backing and concurrent preparation peaks across admitted VMs/services; include retained/overlapping generations and allocator overhead. Preserve physical, kernel-heap and essential-service reserves. Unused virtual capacity is not committed RAM; free-frame telemetry is not admission. |
| Executable/store limits | [Store admission](../../crates/catten/src/service/store.rs) currently caps an ELF at 4 MiB; service-image cache bytes/counts and bundle limits are separate. Recheck file size, loaded segments/BSS, cache/snapshot peaks and signed replacement headroom after generalizing the runtime. Increase only the limits that the resulting image/workload actually needs. |

### Implementation and qualification order

1. Define the node-to-VM initial-sizing contract and its authority. Capture
   discovered hardware, selected node reserves, effective VM counts/budgets and
   placement. Validate checked size arithmetic and hard limits before allocation.
   An application environment variable or raw CPU/RAM report cannot enlarge
   kernel capacity or its signed thread/stack envelope.
2. Generalize structural capacity and coherent ERTS constructors, then prepare
   the complete selected launch profile fallibly before worker publication.
   Retain one stable owner for every accepted thread, queue, context, memory
   borrow and original sponsor. Known-unstarted rejection can cancel its owned
   preparation; uncertainty after acceptance does not permit replay or an
   automatic restart of partially initialized constructors.
3. If automatic policy allows a smaller initial profile, choose/admit it before
   publication and report the effective choice. Reject an unsatisfied explicit
   minimum rather than silently falling back. Revalidate actual admission at
   commit so concurrent launches cannot each consume the same apparent capacity.
4. Qualify minimum-supported, four-LP and larger supported node configurations,
   with different RAM sizes and competing VM/service budgets. Check that the
   node profile changes appropriately, VM launch obeys it, insufficient resources
   reject cleanly, and existing one-/two-scheduler selections still reproduce.
5. Test the first participant beyond bit 7, highest-slot admission/wakeup, full
   capacity rejection without output mutation, stale generations and reuse after
   exact join. Require four distinct normal-context LP observations for a
   four-scheduler run, shared ETS/messages/GC and bounded failure/replacement
   controls. A four-vCPU boot alone is not four-scheduler qualification.
6. Preserve profile/artifact identities, effective counts, heap/stack/metadata
   occupancy and refusal reasons in the evidence. Requalify management, timers
   and retirement progress under the selected memory/CPU load. No runtime resize,
   forced refund, relaxed cleanup proof or live owner replacement is part of this
   expansion.

See the [current execution limit](../reference/erts-boot-probe.md#two-normal-schedulers).
No capacity, placement or runtime behavior is changed by this follow-up note.

## Acceptance

These gates cover the original eight-participant component. The proposed
hardware-derived expansion has its own qualification steps above.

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
This component step alone did not qualify real managed participants or VM boot;
later integrated execution is recorded in the [current contract](../reference/erts-boot-probe.md).
General time refresh, native I/O dispatch and coordinated shutdown remain open.
