# Native nonyielding iolist helpers

`--native-iolist` follows [tuple/list BIFs](erts-tuple-bifs.md). It builds the
complete actual `erl_iolist.c` and qualifies `erts_iolist_size` and
`erts_iolist_to_buf` in their upstream nonyielding mode. Those public helpers
have no Process argument; their actual traversal disables yielding and never
requires a fabricated Process, scheduler or trap export. Managed iolist BIFs,
iovec conversion, message delivery and interpreter execution remain open.

The shared correction always traverses zero-capacity input. The original helper
returns success for a valid one-byte iolist and capacity zero without examining
the input. The corrected helper returns OVERFLOW; valid empty input, including
deeply nested empty binaries/lists, still succeeds with NULL output and zero
capacity. Invalid types and nonbyte bitstrings return TYPE_ERROR. Before byte
capacity is converted to bit offsets, values above `ERTS_UINT_MAX / 8` reject
with OVERFLOW. That is a numeric-capacity preflight, not arbitrary-pointer or
backing-span validation.

The size traversal also releases its actual dynamic EStack on nonyielding
machine-word overflow. Yielding traversal retains its continuation as before.
That accumulated-size overflow correction is source-derived: the AArch64
campaign does not traverse a machine-word-sized payload. Dynamic stack success,
type-error and copy-overflow disposal are exercised at practical sizes. The
shared source/header behavior intentionally changes; no nonnative preservation
or whole nonnative-runtime qualification is claimed.

Actual static heap factories construct nested byte lists, ordinary binaries,
aligned and bit-offset binary views, improper binary tails and invalid terms.
An independent bit-by-bit oracle checks the flattened bytes, exact size and
remaining-capacity result. Guard bytes check output bounds. Output may already
contain a copied prefix when TYPE_ERROR or OVERFLOW returns; callers retain
that scratch and must not publish it as successful conversion. Ignore the size
output when the sizing helper reports failure. Inputs must be valid acyclic
term storage, remain alive during traversal and be disjoint from writable output.

One containing owner holds the source factory/heap, two known normal binary
references, byte buffers, worker/events and pending timer. Successful and ordinary
error returns release the actual traversal stack before ending the borrow.
First stack allocation and stack growth rejection instead retain every accepted
prefix, original stack backing and input/buffer borrows through terminal abort.
The observed stack pointer is a borrowed witness, never reconstructed cleanup
authority. Worker rejection retains busy TSE and join owner without finalizers
or replay. Readiness, counts and allocator statistics prove no physical release.

Normal exact join ends worker borrows before consuming the two known normal
binary headers with the real release primitive. No generic factory, magic-binary,
node/port or managed cleanup is qualified. The process index and global startup
state remain unchanged except the existing TSE exit-callback observation. Kernel
receipt-owned exact-root reclamation remains separate from local byte disposal.

INFO `erts.iolist` marks success; `erts.iolist.control` records the complete
original-provider counterexample. Both use common console framing. Independent
capture/subscriptions and file/network sinks, yielding iolist BIFs, managed
scheduling/GC, interpreter/BEAM execution and orderly OTP shutdown remain open.

[Bounded literal-reference scans](erts-literal-scan.md) follow this step; they
add no managed collector or literal-retirement authority.
