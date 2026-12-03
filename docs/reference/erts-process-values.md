# Values on an unpublished ERTS pseudo-process

`--native-process-values` follows [trace metadata](erts-trace-metadata.md). It
builds the complete actual `erl_process.c`, `erl_process_dict.c`, `erl_bif_op.c`
and `erl_bif_guard.c`. The actual `erts_init_empty_process` constructor supplies
the upstream pseudo-process used for BIF work. Its PID stays invalid, scheduler
data stays null and the process index stays empty. This does not spawn or publish
a runnable Erlang process.

The containing fixture owns the actual Process, caller-owned term heaps, copied
regions, dictionary, heap-fragment chain, worker/events and timer together.
Caller-owned heap storage is attached after construction and stays borrowed
through exact worker join. Actual process main-lock calls surround dictionary
mutation; exclusive handoff releases the main lock before waking the worker.
This qualifies the configured atomic process-lock implementation without
contention, not arbitrary Process layouts, published processes or lock contexts.

Actual dictionary BIFs exercise collision chains, insertion/replacement, lookup
with and without precomputed hashes, growth, erasure and shrink. The real
dictionary copier writes independent plain terms through a static heap factory.
Real enumeration BIFs exhaust the attached heap and allocate actual linked heap
fragments. Keys and values use immediate and ordinary tuple terms; off-heap
resource owners, binary finalizers and arbitrary magic terms remain unqualified.

The actual function predicate records valid false results and invalid-arity
errors on the constructed pseudo-process. The actual trapping-length helper
consumes an explicit reduction budget, preserves its continuation arguments at
`TRAP`, and resumes when its C caller supplies a new budget. This is helper
execution, not interpreter trap dispatch, managed scheduling or a fabricated
opcode/trap export.

Native dictionary GC entry rejects explicitly before collection or relocation.
Initial-array, growth/shrink reallocation, copy-scratch and heap-fragment
allocation rejection retain every accepted prefix and original backing. A
growth failure may follow publication of a new dictionary entry; it is terminal,
not recoverable rollback. Heap exhaustion likewise retains the partially
advanced operation. No retry or failing-stack cleanup is authorized. Worker
abort retains the main lock, busy TSE, join owner and original memory borrows
until domain abort. Notification, counts and allocator statistics do not prove
physical retirement.

On normal completion, exact join ends worker and result borrows before actual
dictionary erasure. The caller-owned heap is detached after its final use, then
actual `erts_cleanup_empty_process` consumes the known plain fragment chain and
finishes process locks. This is the upstream pseudo-process cleanup path; the
separate live-process `delete_process` path rejects before native teardown.
Generic live-process, literal/NIF, GC and scheduler retirement remain open.
Kernel receipt-owned exact-root reclamation remains separate from C cleanup.

INFO `erts.process.values` uses common console framing after normal cleanup.
Independent log capture/subscriptions and file/network sinks, interpreter/BEAM
execution, live process scheduling and orderly OTP shutdown remain open.

The next opt-in stage qualifies [tuple/list BIFs and logical memory](erts-tuple-bifs.md).

The [inactive native-function continuation](erts-nfunc.md) qualifies real lazy
PSD publication and unused wrapper ownership. Native empty-process cleanup now
rejects live PSD values before teardown and may consume a completely empty PSD
under exclusive lifetime access; generic PSD values and live Process cleanup
remain unqualified.
