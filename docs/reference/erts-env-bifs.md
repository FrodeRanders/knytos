# Native environment BIFs and term ownership

`--native-env-bifs` follows [generated guard dispatch](erts-guard-dispatch.md).
Complete actual `erl_bif_os.c`, `erl_osenv.c` and `binary.c`, with the existing
actual Unicode provider, supply bounded environment BIFs and filename conversion.
This qualifies direct calls to the real BIF entry points on an unpublished
Process; interpreter dispatch and managed execution remain separate gates.

The global environment imports the original signed launch configuration through
[the existing byte contract](application-environment.md). Erlang string terms
convert through the actual native UTF-8 filename helpers. Empty, oversized,
NUL-containing, delimiter-containing and malformed keys reject before lookup or
mutation. Native values reject above the existing 4096-byte bound before their
temporary conversion allocation. Empty values remain valid. Key bounds count
encoded bytes. No nonnative source behavior changes.

`os:getenv/1` returns independent Process-owned character lists; replacing a tree
node cannot invalidate an earlier result. `os:env/0` builds an unordered list of
key/value tuples. Valid UTF-8 becomes Unicode codepoints; invalid native bytes
follow upstream's byte-to-list fallback. Mutations change the synchronized ERTS
tree while the original signed configuration and C `envp` remain available under
their original lifetime contract.

Keep the complete input factory, actual unpublished Process and ordinary fragment
chain, main lock, runtime-owned global tree/rwlock, accepted temporary conversions
and worker/TSE/join/timer owners through every call. Read-only observer pointers
borrow an already-held tree lock; they neither reacquire that lock during terminal
failure nor acquire cleanup authority. A failure during enumeration can retain a
partially constructed key or value before its tuple is published. Allocation
rejection in a fatal converter or result construction retains that entire state
through domain abort without replay, unlocking or failing-stack cleanup.

Environment-node preparation remains fallible before mutation. Its ordinary
rejection returns BADARG, frees accepted conversion temporaries, releases the
normal BIF's tree lock and preserves the previous node and accounting. This
recoverable return is distinct from terminal allocation failure. Exact worker
join precedes exclusive global clear and actual pseudo-process plain-fragment/
lock cleanup. No generic off-heap, NIF, managed or physical-retirement authority
is added; kernel receipt-owned fixture retirement remains separate.

`os:timestamp/0` uses the real common system clock and returns the upstream
megasecond/second/microsecond tuple. Native signal-disposition requests return
BADARG, preserving invalid-option extended information. No Unix signal backend
or lifecycle alias is installed. `os:getpid/0` rejects explicitly before calling
a Unix platform hook; reusable ASIDs and native thread tokens are not substituted
for a Unix process identifier. Ordered stop still follows
[the lifecycle contract](erts-lifecycle.md).

INFO `erts.env.bifs` uses common-console severity/log-ID framing after successful
join and cleanup. Independent capture/sinks, port environments, the remaining
full-registry handlers, managed scheduling, official interpreter/BEAM execution
and orderly OTP shutdown remain open.
