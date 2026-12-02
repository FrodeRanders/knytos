# Native code-table foundation

`--native-code-foundation` follows [post-scheduler startup](erts-post-scheduler.md).
The actual native `erl_init` and qualification entry share debugger initialization,
code-index initialization and fun-table initialization, in upstream order. Atom
initialization remains the next constructor. The qualified profile is the current
optimized, non-JIT, jump-table interpreter build.

| Phase | Entered work |
| --- | --- |
| 0 | Preflight: post-scheduler ready, zero registered progress participants |
| 1 | Actual debugger rwlock; debugger remains inactive |
| 2 | Active/staging index and barrier atomics, modification/staging permissions |
| 3 | Fun staging rwlock and three common staged index tables |
| 4 | Ready, published with release/acquire ordering |

Constructors require startup ownership, the enclosing phase and a fresh local
attempt fence. Rejection retains the complete prefix. Code-permission witnesses
count only initialized mutex/metadata pairs; each completed permission is
unseized, has no owner/callback/queued process, and retains its real tail pointer.
Active/staging indices and the outstanding blocking-barrier count start at zero.
No code permission is seized or handed off, and no barrier executes.

The actual common fun staging constructor initializes its rwlock and entry-byte
atomic before entering the first index. That first index-entry boundary records
lock readiness. Each actual index constructor records completed hash and segment-
directory allocation separately. A failed directory allocation may therefore
retain a fully allocated, zeroed hash while its index remains incomplete. Earlier
completed indices remain owned. An empty index has a directory allocation even
when it owns no entry segments or fun objects.

Snapshots inspect only completed hashes/directories. All three ready tables have
zero objects/entries/entry segments, the actual fun hash/comparison/allocator/free
callbacks and the common 512K-entry limit. Their hashes contain 1536 bucket slots
in total. Empty hash checks walk actual initialized buckets. No callback allocates
a fun object or initializes its dispatch addresses during this qualification.

The complete actual interpreter module compiles and supplies its static unloaded-
fun sentinel and opcode-pointer storage. Snapshot checks inspect the actual
`NIL, NIL, invalid arity, zero opcode` sentinel. The opcode table stays
uninitialized. Retaining those data sections does not execute or qualify the
interpreter loop, dispatch, preloaded code or BEAM modules.

Startup snapshots run only under caller-owned gates or exact joins and take no
locks, including during allocator failure. Native read-only fun-table size/entry-
byte queries reject before readiness. After readiness, a worker borrows the real
fun-table read lock and index atomics with null scheduler TSD. Exact join ends
its borrows before timer/event disposal. Global progress, the idle scheduler
layout and post-scheduler state stay unchanged.

All accepted locks, hashes, directories, original backing and pending timer/worker
borrows remain in the containing runtime operation until confirmed close/join or
terminal abort. Counters, empty structures, logs and timeouts provide no physical
release or replay authority.

Success emits INFO `erts.startup.code`. Code staging/loading, active permissions/barriers,
general fun creation/invocation, interpreter execution, managed scheduling and native
orderly shutdown remain open. The [atom continuation](erts-atom-core.md) uses actual fixed-factory and binary
constructors with native preflight rejection of general growth/cleanup paths.
General process/message factories remain open.
The [empty VM table continuation](erts-table-core.md) initializes exports,
records, modules, registration and the message-reference pool.
