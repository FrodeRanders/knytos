# Complete native ERTS scheduler-layout construction

2026-12-02 (Europe/Stockholm; guest records use UTC), based on
`6dc29856680f49621d023fbbd53b39dcfb3d0d20` plus source
and artifact identities in the [manifest](../../plans/evidence/erts-scheduler-layout/summary.json).

Native fixtures now execute the complete actual `erts_init_scheduling` used by
`erl_init`, after the process core. The constructor creates the real scheduler
layout and its dependencies. It starts no scheduler/aux thread, installs no
scheduler TSD and registers no managed participant.

## Constructor and retained graph

Startup and the complete process core precede an exact one-normal/one-dirty-CPU/
one-dirty-I/O/one-poller profile, with all schedulers online and no dirty
allocator instances. The real progress/queue core must be ready and unregistered.
Preflight precedes mutation and signed layout arithmetic. Phase fences and
accepted-object counters distinguish task pools, run queues, sleep-info arrays,
records/registers, auxiliary queues, migration/suspend state and port-task pools.
Every accepted object, callback borrow, key and original backing stays owned
through terminal failure. No partial destruction, replay or finalizers are
qualified.

The actual layout contains three run queues, their three mutexes and two dirty
sleep-list mutexes; four sleep-info entries; three scheduler records and aligned
interpreter register blocks; and two real dirty shadow `Process` structures.
Those shadows retain invalid IDs outside the empty process table. Every actual
atom-cache map entry starts with the upstream sentinel, without initializing
an atom table. Sleep events, timer wheels and current process/port pointers
remain unstarted.

Five scheduler-specific pools and two port-task pools use the existing actual
preallocator. The port pool prepares its real TSD key for three potential
threads. The actual two auxiliary queues retain their real notify function and
exact sleep-info arguments. Read-only inspection uses `erts_thr_q_inspect(q, 0)`;
no notification, dequeue, finalization or producer is invoked. Migration setup
retains seven free path records plus the eighth published record. Balance and
suspend locks and upstream halt defaults complete the layout.

One native worker inspects the published layout under its real run-queue locks,
with scheduler TSD still null, then returns through the existing process TSE
cleanup path and exact join. Global progress, registration counts, unused
callbacks and wakeup arrays stay unchanged. These observations confer no
scheduler identity, managed grace period or physical-release authority.

| Cases | Qualification boundary |
| --- | --- |
| 300 | Complete actual layout, idle structures, unchanged progress and exact worker join |
| 301–302 | Repeat and worker rejection; worker retains its TSE and exact ASID abort witness |
| 303–304 | Missing process core and invalid online count reject before mutation |
| 305 | First task-pool allocation rejects before new admission |
| 306 | Last run-queue mutex rejects after three run-queue and one sleeper mutex |
| 307 | Third sleep-info allocation rejects with the earlier two blocks retained |
| 308 | Second register allocation rejects with normal record/register and dirty backing retained |
| 309 | Auxiliary queue-vector allocation rejects after its pool is constructed |
| 310–311 | Migration allocation and suspend mutex reject, preserving balance state and accepted path publication |
| 312 | Actual port-pool TSD key rejects after backing allocation, before completed pool publication |
| 313 | Second port-pool allocation rejects after the first pool/key is published |
| 314 | Managed registration still rejects after layout publication |

Allocation injections exercise real separately linked statusless allocator-fatal
boundaries. They do not simulate physical heap/mapping exhaustion. At the port
key boundary, the preallocator retains actual backing in its call before its
completed pointer is returned; a zero completed-pool count does not mean zero
accepted backing. Exact C ABI counters observe the containing heap owner, not
every ERTS carrier suballocation or physical retirement.

## Qualification

Complete process, port-task and external modules plus the fixture compile with
strict warnings. Nonnative preprocessing preserves pinned source behavior. The
retained unwrapped consumer links actual providers, with no strong imports and
only the existing optional weak getentropy probe. Seven omissions remove all
archive copies of the scheduler, atom-cache, port-task, preallocator, queue,
unique-counter or native TSD provider.

The original distinct-identity focused guest passed 26 fixtures and three
controls. The corrected rolling focused guest passed the same 26 fixtures and
three controls with 25 preceding retirement completions. A fresh unfiltered
SMP=2 rolling guest then passed all 240 fixtures and three controls. All launches
used ASID 18, with 239 preceding kernel completion records carrying root
generations 1–239 and the unchanged nonzero principal. All reported
`acknowledged=false forced=false`: these already exited/aborted fixture domains
were reclaimed without claiming cooperative OTP shutdown.

Read-only disk inspection verifies all 264 persisted payloads, disjoint
allocations and the exact reachable bitmap, leaving 39628 free 512-byte blocks.
Immutable identical signed versions share one cache entry; all staged image
payloads are checked against their complete signed hashes. The successful
scheduler case releases 1211 C/runtime blocks with zero remaining, a requested
heap peak of 1847714 bytes and a 960-byte sampled stack. These are containing
C/runtime observations, not a VM suballocator or worst-case stack proof.
Four serial observer tests and seven rolling observer tests pass.

A separate fresh guest using the unchanged named-cache deployment mode passes
12 fixtures and three controls, including the complete scheduler constructor.
This verifies named-image loading after the agent first misses the immutable
selected-version entry. The [result](../../plans/evidence/erts-scheduler-layout/named-cache-result.json)
and raw serial are retained separately.

The campaign preselects a 96 MiB disk: the previous 80 MiB image had only 21397
free 512-byte blocks, and fifteen more executable images would consume most of
that margin. The existing 256 deployment slots, ordinary/total CQ policy,
5000 ms sample age, 180-second boot and 60-second case deadlines remain
unchanged. Production defaults, object-store format, retirement policy, Rust
ownership implementation and runtime ABI are unchanged. The kernel adds a nonowning
completion diagnostic after actual reclamation and registry removal. The agent
can resolve immutable digest-keyed cache entries, with the same full digest and
name-bound signature checks as named boot entries.

The original distinct-identity full campaign passed 238 fixtures, including all
fifteen scheduler cases, then repeatedly rejected `c-erts-cpu-log-failed` with
`HardwareAsidExhausted` until its original deadline. Exited/aborted fixtures
remained desired deployments and retained their scoped owners. The boot's
8-bit hardware ASID pool therefore could not accommodate the complete retained
cohort. This does not establish an ASID allocator defect. The
[original failure](../../plans/evidence/erts-scheduler-layout/failed-asid.json)
and its raw capture remain separate from any passing repeat.

The corrected campaign uses successive signed generations of one identity.
The real agent retains the launch-receipt owner and completes its exact-root
retirement before launching a successor. Every successor must have one preceding
kernel retirement completion record for the previous ASID and principal, with
its captured positive root generation. C exit and log readiness alone supply
no release authority. These console observations are controlled-fixture evidence,
not an authenticated management channel; the real kernel/agent owner enforces
retirement before launch independently of host parsing. The final owner stays
with the agent until guest shutdown.
This exercises a sequential workload, not 240 concurrently desired deployments;
no ASID-width, registry-capacity or deadline expansion is used. Successive
fixtures share the normal principal-scoped adaptive heap history; their signed
stack, thread and grant limits remain those of each original fixture.

The first rolling prototype exposed a separate staging error before any fixture
launched: it retained individually named cache images while all signatures and
descriptors used one logical name. Its
[failed capture](../../plans/evidence/erts-scheduler-layout/failed-cache.json)
records the missing-cache/S3 diagnostic and unchanged deadline. The original
command/result/serial are retained; a runner source snapshot for that prototype
was not captured. The revised staging stores signed versions at immutable digest-keyed cache names. The agent
verifies the complete selected digest and descriptor-bound signature regardless
of locator. A separate [host control](../../plans/evidence/erts-scheduler-layout/cache-name-rejected.json)
rejects verifying a rolling image under its former fixture name; native lookup
and rollout are qualified separately. Named bootstrap image entries remain
available. No live disk is modified by the host. An intervening repeat could not bind QEMU's local QMP
socket under the host sandbox and exited before boot; its
[capture](../../plans/evidence/erts-scheduler-layout/failed-sandbox.json) remains
separate. The passing repeat used the required execution permission.

The [guest result](../../plans/evidence/erts-scheduler-layout/guest-result.json),
[configure result](../../plans/evidence/erts-scheduler-layout/configure-result.json),
[disk inspection](../../plans/evidence/erts-scheduler-layout/disk-inspection.json) and
[reproduction](../../plans/evidence/erts-scheduler-layout/reproduction.json) retain
acceptance evidence, including separate presigning and signed ELF identities.

Success emits INFO `erts.startup.schedulers`. Independent capture and file/network
sinks remain open. The [contract](../../reference/erts-scheduler-layout.md),
[step](../../plans/erlang-m5-scheduler-layout.md) and existing C18 row retain
scope. Scheduler/aux thread entry, managed registration, active queues, timer
wheels, process/port/driver dispatch, later constructors and atom tables, full
VM/BEAM execution and the native orderly shutdown bridge remain open.
