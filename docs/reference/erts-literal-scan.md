# Native bounded literal-reference scans

`--native-literal-scan` follows [nonyielding iolist helpers](erts-iolist.md).
The complete actual `beam_bif_load.c` supplies the two literal-reference scan
helpers and an actual missing-module query over the empty module table. The
experiment uses the actual upstream unpublished pseudo-process constructor,
caller-owned term storage, an actual plain heap fragment and the real global
empty-tuple literal. No synthetic Process, opcode table or literal area is used.

Shared corrections skip absent stack, new-heap and old-heap ranges before
pointer subtraction or traversal, and skip a zero-arity register vector before
forming addresses from NULL. These are valid empty-process states, not malformed
ranges. Nonempty inputs still require valid, consistent storage and synchronization;
the checks do not validate arbitrary addresses. The maximum reduction estimate
also includes argument registers scanned by the helper. A 400-word tuple heap
and 255 borrowed argument slots require two reductions, matching the actual
complete negative scan; the previous formula counts only 401 words and returns
one. This intentionally changes shared source behavior. Whole nonnative-runtime
qualification and nonnative source preservation are not claimed.

The scan checks direct pointer ranges; it does not collect, relocate or free
literals. A positive result requests GC and grants no cleanup authority. The
upstream exception-clearing behavior is retained: an exception value in the
literal span clears fvalue, ftrace and freason. The fixture checks this mutation,
positive and negative heap/fragment/register results, additive reduction charging
and the actual empty-module lookup. The argument vector is a temporary borrow
on a real unpublished Process, restored to NULL/zero before worker publication
and cleanup. Live managed register publication is outside this scope. Old-heap,
message-fragment and dictionary traversal, disabled-GC deferral and large-budget
capping are source retained, not independently guest qualified here.

The code-lifecycle constructor and limit accessors, active old-code scan,
literal release blocking/unblocking, literal GC and pending-purge suspension
reject native calls with ENOTSUP before their first mutation, lock, scheduler
dereference or collection. They do not return substitute successful results.
Guest rejection cases exercise constructor, release blocking and literal GC,
including worker release blocking. Other gates are source-reviewed. The complete
nonnative bodies remain in the provider. The literal collector, purge queues,
block-token ownership, live code loading and managed GC remain open.

One containing owner keeps the real Process, caller heap/register storage,
accepted fragment chain, main lock and worker/events/TSE/join/timer through
terminal rejection. Allocation rejection and unsupported operations preserve the
accepted prefix and original backing without replay or failing-stack cleanup.
Exact worker join ends normal borrows before actual pseudo-process cleanup of
known plain fragments and locks. This supplies no generic off-heap/NIF cleanup,
literal retirement, physical-release or full-runtime shutdown proof. Existing
kernel receipt-owned fixture retirement remains a separate boundary.

INFO `erts.literal.scan` marks successful qualification through common-console
framing. Independent log capture/subscriptions and file/network sinks remain
open, as do managed scheduling, full interpreter initialization, first official
BEAM execution and orderly OTP shutdown.
