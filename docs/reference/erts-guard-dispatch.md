# Native generated guard dispatch and binary views

`--native-guard-dispatch` follows [inactive native wrappers](erts-nfunc.md).
The complete actual generated `erl_guard_bifs.c` and `erl_bif_table.c`, plus
`erl_bif_guard.c` and `erl_bif_binary.c`, supply guard dispatch and binary slicing.
OTP's real generator must reproduce both sources and `erl_bif_table.h` exactly.
All 73 guard function/index/arity bindings must match the pinned `ubif` source
entries and the actual 553-entry catalog. No replacement function table or
handler stubs qualify this boundary.

The bounded consumer retains the actual guard table and actual BSS trap-export
storage. Link-time section collection discards the full BIF registry in that
consumer; compiling its provider does not qualify every catalog handler. The
separate retained-interpreter probe roots the full registry and records its
unresolved handler closure. Neither uninitialized trap storage nor an integer
catalog index supplies callable export or opcode authority.

A real upstream unpublished Process owns its actual ordinary fragment chain and
main lock. A separate static input factory owns one known normal BinRef and its
binary, heap binary, unaligned binary views, tuple/list/map and float values.
Slices may borrow that existing BinRef without acquiring an independent
reference. Keep the entire input owner and original reference live through every
result and worker borrow. After exact join, actual pseudo-process cleanup frees
only its qualified plain fragments and lock; consume the known original normal
binary reference only afterward. Empty snapshots, readiness or a callback return
are not join proof. Generic off-heap, NIF, literal and managed cleanup remain
outside this contract.

Actual function-pointer dispatch checks arithmetic, predicates, comparisons,
map lookup, rounding and bounded length, with ordinary BADARG results. Actual
`binary_part/2,3` checks short copied results and larger views, unaligned source
bits and negative-length normalization against an independent bitwise oracle.
The factory/input graph becomes immutable before worker publication.

Fragment-allocation rejection retains the complete accepted Process/input state,
original backing and main-lock/worker/TSE/join/timer owners through terminal abort
without replay or failing-stack cleanup. Observer pointers and checksums are
borrowed witnesses, never cleanup owners. Accepted fragment user storage is
poisoned before actual upstream initialization so bytewise observations include
no indeterminate padding.

The native length wrapper permits actual bounded success. Its real helper can
consume reductions and set TRAP or BADARG before reaching an unsupported trap or
error-dispatch branch. That late branch rejects before consulting uninitialized
trap exports, retaining the already-mutated state; it is not a pre-mutation
rejection or rollback. Actual guard-trap initialization separately rejects at the
existing opcode-readiness gate before writing trap metadata. Nonnative provider
preprocessing remains unchanged.

INFO `erts.guard.dispatch` uses common-console severity/log-ID framing after
successful join and cleanup. Independent capture and file/network sinks, managed
length continuations and error dispatch, opcode/trap publication, scheduler
participation, official interpreter/BEAM execution and orderly OTP shutdown remain
open. Exact fixture-domain retirement receipts do not qualify full-VM shutdown.
