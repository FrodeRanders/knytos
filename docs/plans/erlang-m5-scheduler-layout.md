# M5 complete scheduler-layout construction

Select `--native-scheduler-layout` after `--native-process-core`. Execute the
actual `erts_init_scheduling` used by native `erl_init`, with one normal, one
dirty CPU and one dirty I/O scheduler, one poller and no dirty allocator
instances. Constructing these records does not start scheduler threads, install
scheduler TSD, register participants or execute Erlang processes.

## Acceptance

- Compile complete common process, port-task and external modules plus the
  fixture under strict warnings. Preserve nonnative sources, link an unwrapped
  retained consumer and reject seven provider omissions after removing every
  archive copy of the omitted member.
- Require fresh startup after the process core, the exact reviewed counts and
  the real unregistered progress/queue core. Fence each constructor stage before
  entering fallible work. Retain all accepted pools, arrays, locks, callback
  bindings, keys and original backing through terminal rejection.
- Construct actual task/request pools, three run queues with five mutexes,
  four sleep-info entries, three scheduler records/register blocks, two dirty
  shadow processes, two auxiliary queues and their real callback bindings,
  migration/suspend state and both port-task pools. Preserve upstream halt
  initialization and the actual atom-cache map constructor.
- Inspect idle run queues and every atom-cache sentinel, register alignment,
  sleep-info links/null events, unstarted timer wheels, empty process table and
  dirty shadow metadata. Observe seven free migration records and the published
  eighth record. Do not equate empty queues or records with a running scheduler.
- Have one real native worker inspect the published layout without installing
  scheduler TSD. Require exact join before releasing event/payload borrows.
  Verify unchanged global progress, zero registration counts and real unused
  progress callbacks before/after construction and the worker.
- Reject repeat, worker, missing-process-core and invalid-count entry. Inject
  first pool, last run-queue mutex, last sleep block, second register block,
  auxiliary queue-vector, migration backing, suspend mutex, port TSD key and
  second port-pool rejection. Preserve the accepted timer and exact prefix.
  Confirm managed registration still rejects after layout publication.
- Run fifteen new cases in a focused guest, then all 240 fixtures and three
  controls in one fresh SMP=2 guest. Preselect a 96 MiB disk: the previous 80 MiB
  campaign had 21397 free 512-byte blocks, and fifteen more executable images
  would consume most of that margin. Keep the existing 256-slot/CQ policy,
  5000 ms clock sample age, 180-second boot and 60-second case deadlines. Verify
  all persisted payloads and the exact reachable bitmap. Use successive signed
  generations of one deployment identity, with immutable digest-keyed images.
  Require the real agent's confirmed retirement and one preceding kernel
  exact-root/principal completion record before each successor. Preserve failed
  unique-identity and cache-staging runs separately. This changes desired-owner
  lifetime; it does not qualify 240 simultaneous deployments or alter ASID limits.

Success emits INFO `erts.startup.schedulers`. Scheduler/aux thread execution,
managed registration, active queues, timer wheels, driver/port dispatch, late
startup constructors, atom tables, full VM/BEAM execution and native orderly
shutdown remain open.
