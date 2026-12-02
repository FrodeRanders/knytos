# Native ERTS scheduler-layout startup

`--native-scheduler-layout` executes the complete actual `erts_init_scheduling`
used by native `erl_init`, through `erts_knytos_init_scheduler_layout`. Startup
must have completed the [process core](erts-process-core.md), with one normal,
one dirty CPU and one dirty I/O scheduler, all online, one poller and zero dirty
allocator instances. The real progress core and queue allocator must be ready
with no registered participants. Validation precedes the attempt fence and
upstream signed layout arithmetic.

| Phase | Retained prefix / entered work |
| --- | --- |
| 0 | Preflight uncommitted |
| 1 | Initial task-pool construction |
| 2 | Run-queue storage and locks |
| 3 | Scheduler sleep-info arrays |
| 4 | Scheduler records, registers and dirty shadow storage |
| 5 | Auxiliary queues, request pools and auxiliary record storage |
| 6 | Balancing, migration paths and suspend state |
| 7 | Port-task pools and key preparation |
| 8 | Upstream halt/random state initialized; layout ready |

Counters mark each accepted array/block and completed record/lock. Snapshots
observe only initialized records and completed pool constructors. A port-pool
TSD-key failure can retain accepted backing within the real preallocator's call
before its completed pointer is published; zero completed pools does not mean
zero accepted backing. All such bytes remain in the containing runtime/C heap
graph through terminal abort. No partial cleanup, replay or finalizers are
authorized by a failure or snapshot.

The native profile constructs three run queues and their three mutexes plus two
dirty sleeper-list mutexes. It initializes two normal/aux sleep-info entries
and one entry for each dirty scheduler. All sleep events remain null; real
scheduler thread entry supplies them later. Three scheduler records receive
actual aligned interpreter registers, atom-cache map sentinels, run-queue/sleep
links and initial counters. Two actual dirty shadow `Process` structures remain
outside the process table with invalid IDs; they are not live Erlang processes.
Timer wheels and current process/port pointers remain unstarted.

Five scheduler-specific pools and two port-task pools use the real common
preallocator. The port-task pool prepares its actual TSD key for three potential
threads. This does not assign an allocator ID to a native worker or start port
execution. The actual two auxiliary queues retain their real notification
function and exact sleep-info callback arguments. Empty-queue inspection uses
`erts_thr_q_inspect(q, 0)`, without dequeue, finalization or notification. Their
null scheduler events must not be used by a producer until actual thread entry
and producer/waiter lifetimes are separately qualified.

Migration construction retains eight actual path records: seven on the private
free list and one published active record. Neither that publication nor idle
run-queue contents supplies managed progress or reclamation authority.
Readiness uses release/acquire ordering. Detailed snapshots are startup-only;
observe under caller-owned gates or exact joins. Native workers may inspect the
immutable constructed layout under this idle qualification, borrowing actual
run-queue locks, while their scheduler TSD remains null. Exact join ends all
worker/event/payload borrows. Each event has one waiter.

The real global thread-progress value, registration counts, callback slots and
wakeup arrays remain unchanged. Managed and registered-unmanaged publication
remain rejected. Scheduler/aux thread execution, active queues and migration,
actual process/port dispatch, scheduler timer wheels, late startup constructors,
atom-table initialization, VM/BEAM execution and the
[native lifecycle bridge](erts-lifecycle.md) remain open.

The [post-scheduler continuation](erts-post-scheduler.md) initializes the actual
unbound topology and GC startup core before heap-size normalization. It preserves
the idle layout and unregistered progress cohort.
