# Native post-scheduler startup

`--native-post-scheduler` follows the complete idle
[scheduler layout](erts-scheduler-layout.md). Native `erl_init` and qualification
share the same guarded sequence of actual common constructors.

| Phase | Entered work |
| --- | --- |
| 0 | Preflight, requiring the completed layout and zero registered progress participants |
| 1 | Common late time setup and the existing native 64-bit counter hook |
| 2 | CPU topology lock, scheduler binding records and counter-group map |
| 3 | GC heap-size table, normal/dirty statistics, mutex and request pool |
| 4 | Common late allocator hook |
| 5 | Actual heap-minimum normalization |
| 6 | Ready, published with release/acquire ordering |

Late time setup installs no wrap extender or refresh producer. The common late
allocator hook is empty in the pinned source. Neither hook starts a worker.

Topology retains the early fallback: CPU counts are unknown, no topology is
available and binding is disabled. The actual scheduler binding record has
`bind_id = bound_id = -1`. There is no reader-group map. The single counter
group has an actual empty map, one callback record bound to the real flexible
counter callback, and its original null argument. No callback is invoked;
thread reader-group assignment, scheduler IDs, discovery and affinity remain
unqualified.

Topology stages distinguish entering rwlock creation, a prepared/held lock,
the complete scheduler map, group construction and completion. Allocation
rejection while holding the lock retains it. Callback allocation can succeed
before group-map allocation rejects, leaving private accepted backing in the
original constructor/containing heap graph. A null published map is not proof
that no callback was allocated. There is no partial cleanup or replay.

GC stages distinguish table construction, completed heap table/normal statistics,
prepared dirty mutex, initialized dirty statistics and completed request pool.
The real Fibonacci/20-percent table is immutable after publication. Both normal
and dirty statistics start at zero. Constructing their mutex and request pool
supplies no garbage collection, active statistics requests, process heaps,
managed participants or reclamation authority.

`erts_next_heap_size` keeps the common lookup algorithm. Native entry requires
the published table, offset zero or one, and an input whose rounded result plus
offset remains inside the initialized prefix. Invalid entry rejects before an
uninitialized/out-of-range table access. The indexed read-only observation
helper leaves its destination unchanged on invalid state/index. A worker can
read the immutable table with null scheduler TSD; exact join ends its borrows.

Detailed snapshots are startup-only under caller-owned gates or exact joins.
They acquire no topology/GC lock, including after failure while a lock is held.
Inspect only initialized fields. Accepted locks, maps, callback records, GC
backing, pending timers and original charges remain with the complete runtime
operation through terminal rejection. No destructor or cleanup authority is
inferred from a phase, empty structure, log or timeout.

Tests use controlled non-boundary heap minima 234 and 235 to verify that the
actual normalizer sets both globals to 376. Every published heap-table boundary
and both documented offsets are checked, including the final valid entry and
out-of-range next-entry rejection. Progress and the idle scheduler snapshot stay
unchanged through a native worker's exact join.

Success emits INFO `erts.startup.post`. Scheduler execution, active GC,
statistics delivery, managed callback execution, remaining table/emulator initialization,
BEAM execution, periodic clock refresh and the
[native orderly shutdown bridge](erts-lifecycle.md) remain open.

The [code-table continuation](erts-code-foundation.md) next initializes actual
debugger/code indices and empty staged fun tables while preserving this core.
