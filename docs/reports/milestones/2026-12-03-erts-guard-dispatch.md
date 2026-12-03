# M5 generated guard dispatch qualification — 2026-12-03

The complete actual generated guard table now dispatches bounded BIF operations
on a real unpublished Process. OTP's generator reproduces both generated source
files and the catalog header exactly. All 73 bindings match source declarations,
function aliases, arities and indices in the 553-entry catalog. The complete
actual guard and binary providers supply arithmetic, predicates, maps, floats,
ordinary BADARG, bounded length and `binary_part/2,3` behavior.

The slice oracle compares each output bit independently, including unaligned
source views and negative-length normalization. Larger result views borrow the
input's existing normal BinRef. Exact worker join ends those borrows before real
pseudo-process plain-fragment/lock cleanup, followed by consumption of the known
input binary reference. Generic factory/off-heap/NIF or managed cleanup is not
qualified.

Nine new cases cover normal dispatch/worker handoff; first slice, float and
bigint fragment-allocation rejection; late length TRAP and BADARG dispatch;
worker fragment-growth rejection and terminal retention; and actual opcode
readiness rejection during guard-trap initialization. Failure retains accepted
Process fragments, original binary owner and complete worker/TSE/join/timer
state without replay. The actual length helper may already consume reductions
before the native late-dispatch gate; the retained state is not rollback.

All four complete providers and the fixture compile with strict warnings.
The retained guard/Process consumer links with no strong imports; only optional
weak getentropy remains. Six omission controls remove every copy of the guard
table, trap storage, binary helper, guard provider, Process or allocator provider
and require the expected unresolved symbol. Exact
[reconstruction](../../plans/evidence/erts-guard-dispatch/source-rebuild-result.json)
reapplies the declared patch to reproduce the guard source and Make template;
nonnative preprocessing is unchanged. Byte-exact regeneration and the
[catalog audit](../../plans/evidence/erts-guard-dispatch/guard-dispatch-catalog-audit.json)
retain all generated identities and bindings.

The focused SMP=2 rolling guest passes 20 fixtures and three
controls. The fresh full rolling guest passes all 463 fixtures
and three controls, including nine new cases. Its
462 preceding exact-root retirement observations
cover successive generations on reused ASID 18 and principal
`0x854daa00ca05d5a7`, without forced retirement or lifecycle acknowledgement.
These qualify fixture-domain retirement only. The normal guard fixture exits
with 1239 released blocks, 0 remaining
blocks, 2508902 bytes of requested heap peak and
4032 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 487
persisted payloads, disjoint allocations and the exact reachable bitmap,
leaving 68692 free 512-byte blocks. All
483 staged executable payloads match their signed image
hashes; 4 objects contain runtime store state. The
campaign retains its preselected 256 MiB disk; the preceding campaign left
83591 free blocks. The 256-slot/CQ policy, signed time grants, 5000 ms clock sample
age, 180-second boot and original 60-second transition-plus-fixture deadlines
remain unchanged. Production defaults and storage formats are unchanged.

Four serial-observation and seven rolling-deployment host tests pass. The
manifest verifies 277 repository input hashes and records
108 evidence-file hashes; the frozen export contains 184
input identities.

The bounded guard consumer discards the full BIF registry by section collection;
it retains the real guard table and BSS trap storage without initializing trap
exports. The separate retained `init_emulator` dependency probe roots the real
full registry. Its expected failing link now reports
201 unresolved symbols, against
9 without the new archive. Resolving
`bif_table`, `bif_trap_exports__` and `erts_u_bifs` exposes
195 previously hidden transitive dependencies,
including code loading/emission, ETS, ports, persistent terms, regex,
compression, math and environment handlers. This is an expanded observed closure,
not an interpreter-readiness measurement. The
[probe](../../plans/evidence/erts-guard-dispatch/interpreter-probe-result.json)
retains both commands, symbol sets and expected failure diagnostics.

The [contract](../../reference/erts-guard-dispatch.md),
[manifest](../../plans/evidence/erts-guard-dispatch/summary.json) and
[reproduction commands](../../plans/evidence/erts-guard-dispatch/reproduction.json)
retain scope, identities and diagnostics. INFO `erts.guard.dispatch` preserves
severity/log-ID common-console framing; independent capture and file/network
sinks remain open. Managed continuations/error dispatch, trap/opcode publication,
remaining registry handlers, official interpreter/BEAM execution and orderly OTP
shutdown remain open.
