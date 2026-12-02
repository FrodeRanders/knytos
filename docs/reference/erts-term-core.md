# Native term hashes and static maps

`--native-term-core` follows [BIF metadata](erts-bif-core.md). Its archive contains
complete actual `erl_term_hashing.c`, `erl_map.c`, `erl_arith.c`, `io.c` and
`erl_node_tables.c`. Section retention selects the real arithmetic zero helper
and I/O/node globals needed by hashing. Port and node tables are not initialized;
no port/node resource operation or fake Process is supplied.

The containing experiment owns the static heap regions and off-heap lists
used by actual factories. The fixture constructs numbers, atoms, tuples/lists, binaries/bitstrings and maps
through the real providers. Flatmaps and HAMTs cover the 32-entry boundary and
worker construction with reversed input. Duplicate-key rejection returns
`THE_NON_VALUE` after consuming factory space; rejection never authorizes
rewinding the heap cursor.

Portable hashes are checked against 41 independent `erlang:phash2(Term,1 bsl 32)`
vectors from host OTP 29, ERTS 17.0.3. Target sources are pinned to OTP 29.1.2.
The host version difference is recorded explicitly; internal hash values are
only checked for consistent repeat/salt-zero/map-hash behavior inside the same
native runtime. These are not cross-version internal-hash or security guarantees.

One containing experiment owns both factories, original bytes, borrowed terms,
three reference-counted normal binaries, worker/events and the pending timer.
Unaligned views borrow existing binary references. Those references stay live
through exact worker join, then each known normal reference is consumed once by
`erts_bin_release`. General factory/node cleanup, process heaps, PID/port/ref/fun
hash paths and managed operations remain unqualified.

Allocator rejection preserves accepted hash stacks, the original resize buffer,
map scratch, factory regions, binary borrows and original backing through terminal
abort. The worker rejection retains its busy thread-specific event and containing
join owner until domain termination. No C finalizer, partial cleanup or replay
occurs. Allocation counters describe the C backing graph, not every carrier
suballocation; neither counters nor logs prove physical root retirement.

## Shared IOV tail correction

Pinned `erts_iov_block_hash` used the last fragment length `bsz` instead of the
accumulated partial-block length `bix` on finalization. Bytes `[1,2,3,4,5]`, split
2+3 with seed 12345, give flat hash **2893811518** but original IOV hash
**1114824099**. The corrected IOV result is **2893811518**. The staged source
includes this intentional shared correction for native and nonnative builds;
only the other four modules are byte-preserved. The qualifier checks the exact
one-line difference and retains the complete original module for a native
counterexample control. Exact source-extracted bodies reproduce both results on
the host, without a substitute hash implementation.

The actual external-term encoder calls this helper for `DFLAG_LOCAL_EXT`.
Encoder/decoder execution and external-term compatibility are not qualified here.
Portable term hash outputs and the Knytos object-store format/extent allocator
are unchanged by this correction.

Incremental hashing retains its state across calls and consumes the returned
work count until done. The requested budget is soft: the implementation rounds
to twelve-byte blocks and may process a block even for budget zero. It supplies
no strict latency bound or readiness notification. Completed states are not
replayed. Split matrices include empty vectors with valid base pointers.

INFO `erts.terms` records success; INFO `erts.terms.control` records the original
provider counterexample. Both use common console framing. Independent capture,
subscriptions and file/network sinks remain open. Interpreter initialization,
authenticated BEAM loading/execution, managed scheduling, general factory
cleanup and orderly OTP shutdown remain open.

The [empty code-storage continuation](erts-code-storage.md) adds actual catch
and range constructors without entering the interpreter or loading code.
