# Transactional native binary I/O queues

`--native-io-queue` follows [value copying](erts-value-copy.md). It builds the
complete actual `erl_io_queue.c`, with an intentional shared append/prepend
correction and native ordinary-binary validation. This qualifies synchronous
binary-buffer ownership. No Port, NIF callback, descriptor or transport runs.

Pinned normal-mode prepend publishes a null backing binary and leaves its payload
pointer unset for a vector whose `binv` is null. Append can instead publish copied
entries before a later allocation rejects, returning `-1` with an unchanged byte
counter and partially advanced pointers. Source inspection also shows driver-mode
prepend writing its payload pointer into the old head slot before decrementing
the head. The replacement publishes both modes into the new slot. Its normal allocator path can terminate
rather than report recoverable allocation rejection. The corrected shared source
prepares all fallible work before publication in either direction and uses the
actual fallible normal-binary allocator. Nonnative source behavior intentionally
changes too; no byte-preservation or whole nonnative-build claim is made.

One `PreparedIOQueue` owns its captured elements, all newly copied binary owners
and both potential queue-capacity vectors. Up to five captured elements live
inline; larger snapshots are admitted fallibly. Existing binary owners stay
borrowed until commit. On rejection the consuming release helper frees only new,
unpublished binary/storage prefixes. The accepted queue, reference counts and
caller-owned input remain unchanged. After preparation and capacity admission,
commit cannot reject: new binary owners move once and borrowed binaries gain
one reference per new queue entry. Capacity replacement moves existing references
without releasing their backing. Only completed success publishes the byte count.

Input capture precedes in-place moves or replacement of queue-owned vector
storage. Thus a queue can append/prepend its own peeked contents safely. The old
peek expires at the mutating call; callers reobserve through the queue afterwards.
This does not extend borrowed peek lifetimes past mutation. Ordinary caller-owned
vectors remain unchanged, including skipped bytes. Empty vectors are ignored.

Queue byte totals and size addition are checked before copying. Capacity growth
checks signed element counts and allocation-size multiplication. Native input
requires a live initialized queue, ordinary normal/driver binary flags and spans
within the referenced binary. Writable/magic buffers and resource-bearing
finalizers remain unqualified. C callers still own valid argument storage;
these checks are not arbitrary-pointer validation or an authorization boundary.

The containing fixture owns the queue, original binary, input regions, worker/
events and timer. Its reference census includes the original owner's reference
and every queued occurrence, including repeated aliases of newly copied binaries.
Partial drains retain backing for remaining bytes; complete drain releases binary
references but retains vector capacity. `erts_ioq_clear` consumes the remaining
vectors and references exactly once. Reinitialization starts a separate empty
operation; a cleared queue rejects further enqueue until initialized again.

Allocation rejection is synchronous and unstarted: all unpublished owners are
confirmed released before a fresh retry. This is distinct from timeout, readiness
or uncertain completion and gives no replay authority for accepted queue work.
Worker handoff retains original/input borrows through exact join. Terminal worker
abort retains the accepted queue graph, busy TSE, join owner and pending timer
without a C finalizer or failing-stack cleanup. Kernel receipt-owned retirement
remains separate from buffer frees, counts and logs.

Both normal and driver representations use real binary allocation/refcount/free
providers in ordinary EL0 startup/worker context. This does not qualify hardware
or Port context, arbitrary enclosing locks/IRQ masks, driver callbacks, NIF entry,
iodata conversion, general magic-binary finalization or network/file operations.
The two original-provider controls safely record bad metadata and then explicitly
clear the complete original queue owner; they never read a null payload or replay
an ambiguous partial operation.

INFO `erts.ioq` and `erts.ioq.control` use common console framing. Independent
capture/subscriptions and file/network sinks, interpreter/BEAM execution, managed
scheduling and orderly OTP shutdown remain open.

The next opt-in stage qualifies [partial trace metadata](erts-trace-metadata.md).
