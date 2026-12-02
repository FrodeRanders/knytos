# Native value copying and interpreter lookups

2026-12-02–03 (Europe/Stockholm; guest records use UTC), based on `96bde9fa`
plus source and artifact identities in the
[manifest](../../plans/evidence/erts-value-copy/summary.json).

Signed native fixtures execute actual flat sizing, nonsharing value copying,
ordinary/prehashed map lookup and fun-arity predicates from complete `copy.c` and
`beam_common.c`. Both modules match the pinned source byte-for-byte. The helpers
operate on caller-owned regions; no placeholder Process or instruction labels
are supplied. The interpreter remains uninitialized.

## Copies and retained graph

Actual `size_object_x` determines each reservation in a bounded static factory;
actual `copy_struct_x` produces a startup copy and then a worker copy of that
copy. All 41 existing value vectors are checked by destination cursor/size,
actual equality and independent OTP portable hash values. Native internal hashes
stay within-runtime checks. Canonical constants remain shared as permitted by the
real copier. Source terms and startup metadata remain unchanged. Heap word counts
are representation-dependent, without a portable-layout claim.

The real `get_map_element` and `get_map_element_hash` helpers exercise present
and absent keys across empty/small flatmaps and 33/64/256-entry HAMTs. A real
singleton map with a deep compound key exercises equality against copies in
separate heap regions. The real `is_function2` predicate checks all nine retained
trap-fun literals at correct/wrong arity and rejects the value vectors. No fun or
BIF is invoked.

The complete experiment owns source/destination factories, all term regions,
off-heap lists, original bytes, worker/events and the pending timer. Three
original normal binary references stay live; each copy generation adds four
headers sharing the 65-byte binary and the large binary's three views. The
aligned comparison binary remains original-only. A census checks each header's
kind, flags and original Binary identity against actual atomic refcounts. All
three graphs stay owned through exact worker join; explicit release then consumes
worker, startup-copy and original headers in order, checking remaining counts.
General factory/off-heap/node cleanup and resource-bearing finalizers remain open.

Size traversal and deep-key equality use different comb shapes to exercise their
actual stacks. Allocation rejection retains the graph; reallocation rejection
also retains the first accepted stack buffer. Factory capacity rejection precedes
new binary reference acquisition. Worker rejection retains its completed copy
graph or rejected factory, busy TSE, containing join owner and pending timer.
No C finalizer, partial cleanup or replay is added.

| Cases | Qualification boundary |
| --- | --- |
| 424 | Two copy generations, 41 vector checks, map/fun helpers, full reference census and exact join |
| 425–426 | Size traversal first stack allocation and stack reallocation rejection |
| 427 | Worker size rejection with its completed copy graph retained |
| 428–429 | Compound-key equality stack allocation and reallocation rejection |
| 430 | Worker equality rejection with completed copies and join owner retained |
| 431–432 | Startup/worker destination factory capacity rejection before new references |

## Qualification

Complete modules and the fixture compile with strict warnings. An unwrapped
retained consumer links without strong imports; only optional weak getentropy
remains. Eight provider omissions remove all copies of the copy, interpreter
helper, map, hash, bitstring, factory, utility or atom provider before requiring
rejection.

The separate retained `init_emulator` consumer still fails linkage with 81
unresolved symbols, against 106 without the value-copy archive in the same
export. The complete modules supply 29 formerly missing symbols and expose four
new first-level dependencies: `erts_suspend_process_on_pending_purge_lambda`,
`erts_trace_exception`, `erts_u_bifs` and `monitor_long_schedule_proc`. These
counts inventory the current closure; they do not measure readiness. Process,
exception and instruction paths in those modules remain unexecuted. The
[probe result](../../plans/evidence/erts-value-copy/interpreter-probe-result.json)
and captured commands/diagnostics preserve this open boundary separately from
the passing five-helper qualification.

The focused run passes 20 fixtures and three controls. The fresh
full SMP=2 guest passes all 358 fixtures and three controls, including all
9 new cases. Its 357 preceding retirement observations cover root generations
1–357 on reused ASID 18, with the same principal and no forced retirements.
The normal value-copy fixture exits with 1232 released blocks,
0 remaining blocks, 2507413 bytes of requested heap peak and
1344 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 382 persisted
payloads, disjoint allocations and the exact reachable bitmap, leaving
21381 free 512-byte blocks. All 378 staged executable payloads
match their signed image hashes; 4 objects contain runtime store
state. Four serial-observation and seven rolling-deployment host tests also
pass. The manifest verifies 248 repository input hashes and records
hashes for 90 evidence files, covering the export, focused guest, full guest and
unresolved interpreter dependency probe.

The three caller-owned term regions reserve 655360 static image bytes: 16384
source words and two 32768-word destinations at eight bytes per word. Other
fixture/runtime metadata is separate. C counters observe allocator backing,
excluding these static regions and individual carrier suballocations. Neither
these bounds nor sampled stack use establish full-VM limits.

The campaign keeps the 160 MiB disk: the preceding run left 44482 free 512-byte
blocks. Existing 256-slot/CQ policy, signed time grant, 5000 ms clock sample age,
180-second boot and original 60-second transition-plus-fixture deadlines remain.
Production defaults, object-store format and allocation policy are unchanged.
No kernel, service, Rust ownership, syscall or runtime ABI changes are included.

Successive signed generations use the real receipt-owned deployment agent and
require preceding exact-root/principal reclamation observations. Logs, refcounts
and C exit do not supply retirement authority. The final owner stays with the
agent until guest shutdown. This qualifies a sequential workload, not concurrently
desired domains or full native ERTS shutdown.

See the [guest result](../../plans/evidence/erts-value-copy/guest-result.json),
[configure result](../../plans/evidence/erts-value-copy/configure-result.json),
[disk inspection](../../plans/evidence/erts-value-copy/disk-inspection.json),
[reproduction](../../plans/evidence/erts-value-copy/reproduction.json),
[contract](../../reference/erts-value-copy.md) and
[acceptance](../../plans/erlang-m5-value-copy.md).

INFO `erts.values` uses the common console; independent capture and sinks remain
open. Process/message/shared copying, writable/magic binaries, PID/port/ref/fun
copying, literal purge, interpreter/BEAM execution, managed scheduling and orderly
OTP shutdown remain open.
