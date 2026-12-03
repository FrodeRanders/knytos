# Native ERTS process-index startup

`--native-process-core` shares the actual `erl_init` continuation after the
[VM foundation](erts-vm-foundation.md) with
`erts_knytos_init_process_core(ncpu, size, legacy)`. The real common filename and
process constructors run in order. Startup must be fresh, the foundation ready,
size within upstream process-table bounds and legacy mode disabled. Upstream
CPU-count handling is preserved; the qualified fixtures pass -1 (unknown CPU
count), not a claim of hardware discovery.

| Core phase | Retained prefix / entered work |
| --- | --- |
| 0 | Preflight uncommitted |
| 1 | Common filename policy may have entered |
| 2 | Filename policy ready; process construction may have entered |
| 3 | Process constructor complete; empty index ready |

Process phases distinguish index-lock entry, process-list pool entry, table
entry and completion (1–4). Index-lock witnesses count each accepted mutex and
record installation of the real process TSE exit handler. Table phases mark
rwmutex entry, accepted rwmutex, accepted backing and completed layout (1–4).
Detailed startup snapshots observe actual pool/table fields only after their
relevant construction. Runtime owns all accepted objects through terminal
failure; no partial cleanup, replay or finalizers are authorized.

Native filename encoding defaults to UTF-8. Startup may explicitly select
Latin-1, a valid upstream warning mode and the Latin-1/Unicode printable range
before construction. Invalid values, worker setters and late setters terminate
before mutation. Publication freezes these ordinary fields before native
workers read them; readiness uses release/acquire ordering. Locale variables do
not infer this native policy. This does not provide filesystem operations,
filename conversion, shell behavior or full Erlang character semantics.

The actual process constructor creates 1024 index mutexes, installs its TSE
cleanup handler, creates a scheduler-specific 200-block process-list pool and
constructs the nonlegacy process table. The pool layout references the existing
one-scheduler configuration, without publishing a scheduler or advancing managed
progress. The index allocation uses upstream rounding and cache-line placement.
`erts_ptab_mem_size` is upstream's reported size; it is not the full allocator
charge or a physical-retirement receipt.

The qualified tables contain 1024 or 2048 empty entries and one complete
permutation of free identifiers. A native worker borrows the actual read lock
and index mutexes, then returns through the real process TSE cleanup callback.
The callback counter is an observation of that function, not a thread retirement
receipt. Exact join ends all worker/event/payload borrows. Events each have one
waiter and stay owned until join and exclusive destruction.

Snapshots, empty slots, counts and readiness confer no authority to allocate,
retire or recycle a live process. Process creation and deletion, process locking
on actual processes, scheduler thread entry/managed registration, atom tables,
periodic clock correction, official VM/BEAM execution and the
[native lifecycle bridge](erts-lifecycle.md) remain unimplemented.

The later [scheduler-layout step](erts-scheduler-layout.md) executes the complete
scheduler constructor without starting threads or registering participants.

The [post-scheduler continuation](erts-post-scheduler.md) follows the completed
idle scheduler layout with actual unbound topology and GC startup state. It
leaves this process table empty and grants no live-process or collection scope.

The [pseudo-process value stage](erts-process-values.md) later executes the real
empty-process constructor without publishing an identifier. Live process creation
and deletion remain outside that scope.
