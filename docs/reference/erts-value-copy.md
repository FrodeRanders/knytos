# Native value copying and interpreter lookups

`--native-value-copy` follows [empty code storage](erts-code-storage.md). Its
archive contains complete byte-preserved pinned `copy.c` and `beam_common.c`.
The retained actual providers include `size_object_x`, `copy_struct_x`,
`get_map_element`, `get_map_element_hash` and `is_function2`. This is a
process-independent value profile; no placeholder Process, scheduler participant,
BIF execution or instruction dispatch is supplied.

The source region has 16384 words and each destination 32768 words; at eight
bytes per word the three regions occupy 655360 static image bytes. These are
fixture bounds, not a full-VM heap budget.

The containing experiment owns the source factory, two destination factories,
all heap regions/off-heap lists, original bytes, copied terms and worker/timer
state. Actual flat sizing precedes the destination factory's checked reservation.
Actual nonsharing copying then uses exactly that region and its off-heap owner.
The resulting cursor and recomputed size must match the reservation. Canonical
constants can remain shared; other value structures are copied without changing
the source. General sharing-preserving algorithms and literal purge options are
not exercised.

Forty-one numeric/atom/tuple/list/binary/bitstring/map values are copied at startup
and again by a worker. Actual equality and the independent OTP portable hash
oracle check both generations. Internal hashes are compared inside the native
runtime only. Flat size is representation-dependent; no portable heap-layout or
cross-version internal-hash guarantee is claimed.

Three original normal binary references remain owned. Each copy generation adds
four headers: one for the 65-byte binary and three for the large binary and its
two unaligned views. The aligned comparison binary stays original-only. Every
header is checked against the three original Binary identities, normal flags and
an atomic reference count equal to the full live census. Worker copies borrow the
startup copies; all three graphs remain owned through exact join. After term
borrows end, worker headers, startup-copy headers and original headers are each
consumed once by `erts_bin_release`, checking the remaining census between stages.
This does not qualify generic factory/node cleanup or resource-bearing finalizers.

Actual map helpers cover present/absent small keys across flatmaps and HAMTs.
A singleton compound-key map also exercises equality of deep terms in distinct
regions; its query key is a real copied term. Ordinary and prehashed results
match. The actual fun-arity predicate reads all nine existing immutable trap-fun
literals and rejects nonfun values or wrong arity. No fun is called or copied as
an owned resource.

Stack allocation/reallocation rejection preserves the live copied graph, original
resize buffer and factory cursors through terminal abort. Size traversal uses a
comb with a boxed pending sibling; deep compound equality uses the opposite comb
shape to grow its own work stack. Static-factory capacity rejects before the copy
can acquire another binary reference. Worker failures retain their busy TSE,
containing join owner and pending timer. No finalizer, cleanup ladder or replay
occurs. C backing counters do not census every carrier suballocation and grant
no physical retirement authority.

The profile excludes Process heaps, message/fragment movement, sharing-preserving
copying, writable/magic binaries, PID/port/reference/fun copying, external node
ownership and literal purging. Whole-module compilation does not qualify those
paths. Signed `time=call` remains required for integrated early startup. Exact
root retirement remains with the real receipt-owned deployment agent.

INFO `erts.values` uses common console framing. Independent capture/subscriptions
and file/network sinks, interpreter/BEAM execution, managed scheduling and
orderly OTP shutdown remain open.

The [binary queue continuation](erts-io-queue.md) adds transactional ordinary
binary-buffer queues, with shared append/prepend corrections.
