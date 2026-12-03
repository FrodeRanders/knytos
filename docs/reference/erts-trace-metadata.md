# Native trace metadata

`--native-trace-metadata` follows [binary queues](erts-io-queue.md). It builds
the complete actual `erl_trace.c`, `erl_bif_trace.c` and `beam_bp.c`. The explicit
`erts_knytos_init_trace_metadata` stage constructs the independent metadata
prefix; it does not report success from either full upstream trace initializer.

The upstream full trace initializer starts a detached managed system-message
dispatcher. Full BIF trace initialization also constructs a trap export using
real interpreter opcodes. Neither prerequisite is qualified yet. Native calls
to `erts_init_trace` and `erts_bif_trace_init` reject before mutation. No fake
Process, scheduler registration, opcode label, NIF or dispatcher substitutes for
those prerequisites.

The partial stage requires the real empty code-storage constructor, startup
thread context, no managed/unmanaged progress participants and no previous
attempt. It initializes the actual system-trace RW lock, calls the actual
legacy-session constructor, then initializes the actual session-list RW lock,
cleaner mutex and new-process/port trace counters. The real NULL-process profile
clear path resets profile metadata. Sequence tracing stays nil and the logger
starts at the actual `logger` atom. The actual tracer initializer constructs its
RW lock and empty hash with all seven real callbacks. Finally the actual
breakpoint constructor initializes its atomic index and dirty-index mutex.

This is a partial constructor composed of actual upstream lower constructors
and lock/counter initialization. It deliberately omits the dispatcher and trap
export, and remains a separate opt-in stage in the fixture startup sequence.
The legacy session's `ALIVE` state describes initialized metadata; it does not
mean tracing or message delivery is running.

Startup-only scalar observations expose completed prefixes. Native worker reads
use actual logger/profile/monitor getters and a read-locked lookup in the real
empty tracer hash. The actual weak-reference helper writes `{legacy,default}`
into caller-owned tuple storage. This is a legacy metadata tuple, not a dynamic
session owner or proof of trace-reference resolution. Logger metadata admits
only `logger` and `undefined`; invalid values reject without mutation. It does
not implement a logging transport. Active monitor/profile changes, system
message delivery and tracer-hash clearing outside initial construction reject.
Other active trace paths remain unqualified.

The containing fixture retains accepted locks, session state, counters, hash
header/directory/callbacks, breakpoint state, original backing and pending timer.
Fault injection rejects each constructor lock and each of the hash's two
allocations at the actual provider boundary. Hash directory rejection retains
the private header and held tracer lock; its uninitialized bucket pointer is
never read. Terminal failure does not unwind or retry the partial constructor.
Worker terminal cases retain the busy TSE, join owner and original borrows
through domain abort without C finalizers. Normal worker borrows end at exact
join before existing C plain-backing disposal. This supplies no generic trace
teardown, active callback reclamation, physical replay or arbitrary lock/IRQ
context qualification. Receipt-owned root retirement remains separate.

INFO `erts.trace.metadata` uses the common console framing after normal exact
join. Independent userspace log capture, subscriptions and file/network sinks
remain open, as do managed trace dispatch, dynamic sessions/NIFs, interpreter
initialization, BEAM execution and orderly OTP shutdown.

The next opt-in stage qualifies [unpublished pseudo-process values](erts-process-values.md).
