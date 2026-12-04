# M5 environment term BIF qualification — 2026-12-04

The complete actual OS BIF, common environment and binary providers now connect
signed launch configuration to Erlang environment string terms. Actual Unicode
filename helpers perform nested-list conversion and decoding, with upstream's
byte fallback for invalid UTF-8. Empty and oversized native keys reject before
lookup; oversized values reject before temporary conversion allocation. These checks preserve the byte policy;
nonnative source preprocessing remains unchanged.

The normal fixture checks launch values, empty/absent results, nested Unicode,
malformed/oversized inputs, replacement, independent older results, long/maximal values, unordered enumeration, unset and empty clear.
ERTS mutations preserve the original signed configuration and C environment.
An injected node-preparation rejection returns BADARG, releases its accepted
temporary conversion and normal tree lock, and preserves the old value and
accounting. A real common timestamp is bounded by independent C clock samples.
Signal requests reject without a Unix signal backend; invalid options retain
extended BADARG information. Unix PID lookup rejects explicitly before any
platform call, with no ASID/thread-token substitution.

Seven new cases cover normal execution; startup/worker temporary-allocation
failure; first result-fragment and late enumeration-fragment failure; worker
terminal retention; and unsupported Unix PID lookup. Late enumeration retains
an actual accepted partial key/value fragment while borrowing the locked tree.
One containing experiment retains the actual Process, input, accepted conversions,
global tree lock and worker/TSE/join/timer owners through terminal abort without
replay or failing-stack cleanup. Exact join precedes exclusive tree clear and
actual pseudo-process plain-fragment/lock cleanup. Generic off-heap/NIF, managed
and physical cleanup remain unqualified.

All three complete providers and the fixture compile with strict warnings.
The retained environment/Process consumer links with no strong imports; only
optional weak getentropy remains. Seven omission controls remove every copy of
the OS BIF, environment, binary, Unicode, native tree adapter, Process or allocator
provider and require its expected unresolved symbol. Exact
[reconstruction](../../plans/evidence/erts-env-bifs/source-rebuild-result.json)
reapplies the declared patch to reproduce both changed C providers and the Make
template; nonnative preprocessing remains unchanged. The actual binary provider
is byte-identical to the pinned source.

The final focused SMP=2 rolling guest passes 18 fixtures and
three controls. The fresh full rolling guest passes all 470
fixtures and three controls, including seven new cases. All seven new signed
descriptors independently decode to the expected three launch entries. The full
campaign's 469 preceding exact-root retirement observations
cover successive generations on reused ASID 18 and principal
`0x854daa00ca05d5a7`, without forced retirement or lifecycle acknowledgement.
These qualify fixture-domain retirement only. The normal environment fixture
exits with 1240 released blocks, 0
remaining blocks, 2788897 bytes of requested heap peak and
2000 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 494
persisted payloads, disjoint allocations and the exact reachable bitmap,
leaving 55480 free 512-byte blocks. All
490 staged executable payloads match their signed image
hashes; 4 objects contain runtime store state. The
campaign retains its preselected 256 MiB disk; the preceding campaign left
68692 free blocks. The 256-slot/CQ policy, signed time grants, 5000 ms clock sample
age, 180-second boot and original 60-second transition-plus-fixture deadlines
remain unchanged. Production defaults and storage formats are unchanged.

Four serial-observation and seven rolling-deployment host tests pass. The
manifest verifies 280 repository input hashes and records
99 evidence-file hashes; the final frozen export contains
187 input identities.

The retained full-registry `init_emulator` dependency probe still fails linkage,
now with 187 unresolved symbols against
201 without the new archive. Fourteen names
resolve and no names are added. This includes the actual OS BIF providers,
explicit native signal/PID policy, the executed byte-to-list helper and complete
binary providers whose other BIFs remain unqualified. The symbol delta does not
qualify managed binary continuations or interpreter readiness. The
[probe](../../plans/evidence/erts-env-bifs/interpreter-probe-result.json)
retains both commands, symbol sets and expected failure diagnostics.

The [contract](../../reference/erts-env-bifs.md),
[manifest](../../plans/evidence/erts-env-bifs/summary.json) and
[reproduction commands](../../plans/evidence/erts-env-bifs/reproduction.json)
retain scope, identities and diagnostics. INFO `erts.env.bifs` preserves
severity/log-ID common-console framing. Independent sinks, port environments,
Unix PID semantics, remaining registry handlers, managed scheduling, official
interpreter/BEAM execution and orderly OTP shutdown remain open.
