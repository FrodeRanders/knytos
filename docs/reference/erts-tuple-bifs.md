# Native tuple/list BIFs and process-memory accounting

`--native-tuple-bifs` follows [pseudo-process values](erts-process-values.md).
It builds the complete actual `bif.c` and `erl_process_dump.c`. Qualification
executes selected tuple/list BIFs and memory accounting on the actual upstream
unpublished pseudo-process; it does not initialize the interpreter or publish
a runnable process.

Real BIFs construct tuples, read size/elements, replace/append/insert/delete
elements and convert proper lists in both directions. Exact value vectors cover
empty, single-element, first/last positions, immutable source tuples and invalid
indices/types/improper lists. These are plain immediate/tuple terms. General
off-heap resources, fun/NIF finalizers and arbitrary Process contexts remain
unqualified.

The actual dictionary copier is also checked with an independent pair/value
oracle. Both a nested tuple key and tuple value have copied backing. A worker
replaces the source dictionary value while the copied pairs and values remain
unchanged. Caller-owned source and copy regions stay borrowed through exact join.

`erts_process_memory(p, 0)` executes with an empty private signal queue, no
monitors/links, null scheduler data and invalid PID. Checks cover the initial
Process size, attached heap capacity, dictionary allocation and exact increases
from ordinary heap-fragment words. These are ERTS logical diagnostics, not kernel
memory charges, resident bytes or reclamation authority. Signal-in-transit
accounting rejects before observation or queue fetching in this native profile.
Closed pseudo-processes are not queried.

An invalid `make_tuple/3` override can reject with BADARG after allocating a
fully initialized fragment. The pseudo-process retains that fragment and the
original chain, remains usable, and consumes the chain during normal cleanup.
Allocation failures instead terminate while retaining every accepted input,
dictionary/copy region, fragment, lock, timer and original backing. Worker abort
retains busy TSE and join owner without failing-stack cleanup or replay.

Trap-export initialization checks the actual `BeamOpsAreInitialized()` predicate
before touching caller storage. The qualified jump-table profile has no
initialized opcodes and rejects with ENOTSUP; startup/worker canary tests verify
unchanged storage. No opcode labels or initialized trap are fabricated. Successful
trap construction, `erl_send`, group-leader mutation and other active BIF paths
remain unqualified even when the complete provider resolves their link symbols.

The containing owner holds the actual Process, caller heaps, input tuples,
dictionary/copy graph, fragment chain, trap scratch and worker/timer state.
Actual main-lock calls surround mutation and exclusive worker handoff. Exact
join ends normal borrows before dictionary erasure, heap detachment and actual
pseudo-process plain-fragment/lock cleanup. This qualifies the configured atomic
process-lock implementation without contention in ordinary EL0 context, not
arbitrary locks/IRQ masks or generic managed retirement. Kernel receipt-owned
root reclamation remains separate.

INFO `erts.bif.tuples` carries logical baseline/fragment byte values through the
common console. Independent log capture/subscriptions and file/network sinks,
managed scheduling/GC, message delivery, interpreter/BEAM execution and orderly
OTP shutdown remain open.

The next opt-in stage qualifies [nonyielding iolist helpers](erts-iolist.md).
