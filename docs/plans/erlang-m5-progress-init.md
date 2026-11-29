# M5 common thread-progress and thread-queue startup

Select `--native-progress-init` after `--native-check-io`. This step continues
the real startup prefix through `erts_thr_progress_init`, `erts_thr_q_init`
and `erts_init_utils`. It constructs common state; managed scheduler execution,
queue operations, reclamation and complete ERTS startup remain separate gates.

## Construction and publication

The native helper uses the same roster counts as the reviewed early-startup
configuration: one scheduler, one auxiliary thread, one message dispatcher and
one poller occupy four managed slots. The two dirty schedulers occupy two
unmanaged slots, with the async pool disabled. These are reserved slots, not
registered participants or spawned threads.
The [capacity prerequisite](erlang-m5-worker-capacity.md) supplies startup plus
seven workers. Publishing the actual ERTS participant cohort remains open; reserving
six common slots does not close that gate.

Before size calculations or allocation, require startup identity, completed
allocator/errno and check-I/O initialization, an unused attempt fence and that
exact bounded profile. This prevents invalid or overflowing counts from entering
the upstream layout arithmetic. Set the terminal attempt fence before fallible
allocation. Execute the actual common cache-aligned layout construction:
internal data, callback arrays, managed progress cells and all managed/unmanaged
wakeup arrays and bitmaps. Publish the complete core with release/acquire
ordering. No progress value is advanced.

The actual thread-queue constructor then prepares its scheduler-preferred
element allocator through the real `erts_sspa_create` and global allocator.
Its own startup/phase guard precedes mutation. The already completed progress
core remains retained if this later constructor fails. Utility initialization
uses the real common entry point; its optimized non-debug body is empty.
No alternate queue allocator or synthesized roster closes these dependencies.

Common arrays, queue preallocation, launch-time keys and the existing I/O owner
remain one runtime-lifetime graph on the owned C heap. Terminal constructor
failure reports once and aborts the domain without releasing prepared backing,
destroying prior locks, invoking finalizers or replaying initialization.
Normal C exit may dispose plain bytes only after actual peer joins and explicit
terminal close of the Rust-owned I/O backend. This adds no physical-retirement
or concurrent reclamation proof.

## Unmanaged references and remaining gates

After core publication, native startup/workers may use the actual common
unmanaged delay/continue APIs. Each successful delay must retain its returned
handle through the protected borrow and be continued exactly once. Nested
delays retain independent references even when their integer indexes coincide.
These internal ERTS handles are reference-bank selectors, not kernel
capabilities, reusable thread identities or cancellation authority.

No managed participant is registered by this step. The current global progress
value remains at its real preinitialization value; future values remain
unreached. Balanced references, empty callback slots and zero sampled counters
cannot authorize reclamation. Managed and registered-unmanaged publication
reject explicitly before TSD, callbacks, roster counters or registration-barrier
state changes. Those paths require real participants with their complete
callback and waiting lifetimes. No surrogate scheduler record is installed.

The startup snapshot reports actual slot counts, registration counters,
unpublished callback/wakeup counts, requested core bytes, current progress and
atomic unmanaged reference samples. It is a diagnostic, not release authority.
Use real worker gates or exact joins when a stable experiment is required.

## Acceptance

- Compile the whole common progress and queue sources under strict warnings,
  and compile the fixture as C11 with extra warnings treated as errors.
  Preserve nonnative common source behavior.
- Build the queue object through generated emulator Make rules and retain an
  unwrapped constructor/reference consumer. Missing queue, progress,
  allocator bootstrap or check-I/O providers must reject at link time.
- Execute the real constructor sequence and verify four/two reserved slots,
  no registered participants, empty wakeup requests and unchanged current
  progress. Exercise nested worker delays overlapping startup's reference,
  exact joins and balanced release without simulating progress.
- Exercise repeated and worker initialization, rejected unbounded counts,
  missing I/O prerequisite, progress and queue provider-failure contracts,
  rejected participant registration and repeated queue construction. Retain
  complete prefixes and the accepted timer owner through terminal abort.
- Keep injected provider failure distinct from actual heap/mapping exhaustion.
  Preserve original failures separately from successful qualification.
- Run the unfiltered native SMP cohort on the existing explicit 48 MiB disk
  and 256-slot campaign profile. Keep the 5000 ms clock policy and original
  observation deadlines. Verify all stored payloads and the exact bitmap.

The success probe emits INFO `erts.startup.progress` through the checked C log
front end. Independent capture, per-domain/log-ID storage and network export
remain in the [logging plan](userspace-logging.md).
