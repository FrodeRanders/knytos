# Native atom initialization and fixed binary factories

2026-12-02 (Europe/Stockholm; guest records use UTC), based on `6b82b2ae`
plus source and artifact identities in the
[manifest](../../plans/evidence/erts-atom-core/summary.json).

Signed native fixtures now execute the actual `init_atom_table` following the
code foundation. Generated predefined names use the actual atom/literal/binary/
hash/index constructors. Startup ASCII/UTF-8/long-name insertion and native
worker lookup are qualified separately from managed atom creation or a full VM.

## Constructors and retained graph

The current argument profile selects the common 1M-entry limit. Its actual rwlock,
hash, directory and entry segments are initialized before readiness publication.
All 1150 generated names are checked against their canonical ordinal/index and
literal-tagged bitstrings; their combined text is 11941 bytes. Startup insertion
covers ASCII, a non-Latin-1 UTF-8 name and a 255-byte name, plus duplicate lookup
and malformed/overlength rejection without mutation. A native worker looks up
both predefined and startup-created names under the real rwlock, then joins
exactly. Progress and the earlier layout/post/code snapshots remain unchanged.

Partial-prefix counters distinguish accepted atom records, completed literal
registration, hash ownership and indexed entries. The actual hash publishes an
atom before the index allocates its entry segment. Rejection can retain a complete
hash-owned atom/literal without an index entry. A literal-growth control fills
the actual initial literal area, then rejects the next real chunk allocation
with a private atom record and the literal lock retained. No partial destruction,
finalizers or physical replay are added.

The complete common bitstring/message modules supply the static factory and
binary constructors. Native mode/capacity checks preserve the actual fixed-size
cursor path and reject growth before process/message cleanup paths. Binary
validation precedes reference-counted allocation, retaining the actual inline/
reference-counted representations. Tests cover zero bytes, the 64-byte inline
boundary and the 65-byte reference-counted boundary. The containing experiment
owns its off-heap chain and sole normal-binary reference through exact joins,
then consumes it through `erts_bin_release`.

The complete native binary module omits its unused software FP16 helper pair
only when the existing `_Float16` path is selected. This keeps strict warnings
without changing conversion behavior. Nonnative source/header comparisons preserve
the pinned behavior. No substitute binary allocator or node-deletion provider is
introduced; general factory growth/cleanup remains a later integration gate.

| Cases | Qualification boundary |
| --- | --- |
| 345 | Complete predefined table, startup insertion/validation, static binaries, worker lookup and exact join |
| 346–348 | Repeat, worker constructor and missing-code-foundation rejection |
| 349–352 | Rwlock, hash, directory and first atom-record allocation rejection |
| 353 | Real literal-area growth rejects with private atom record and literal lock retained |
| 354–355 | First/second entry segment rejects with respectively 1/1025 hash-owned atoms and 0/1024 indexed entries |
| 356–357 | Unsupported factory mode and insufficient long-binary capacity reject before new binary allocation |
| 358–359 | Managed registration and worker atom insertion remain rejected |

Allocator/mutex wrappers inject at actual status boundaries. These do not simulate
physical heap exhaustion. C/runtime counters observe the containing heap rather
than every ERTS carrier suballocation. Empty structures, failed publication, logs
and timeouts provide no release or replay authority.

## Qualification

Complete atom, message, bitstring and index modules, the generated atom-name
module and the fixture compile with strict warnings. An unwrapped retained
consumer links actual creation, lookup and binary providers with no strong imports
and only the existing optional weak getentropy probe. Nine provider controls
remove all archive copies of atom construction, generated names, bitstrings,
static factory setup, literals, index, hash, rwmutex or Unicode providers before
requiring the expected rejection. The earlier code-foundation archive carries
the actual atom phase observer needed by common index instrumentation; atom
construction remains unstarted during that earlier qualification.

The focused run passes 26 fixtures and three controls. The fresh full SMP=2
guest passes all 285 fixtures and three controls, including all fifteen new
cases. Its 284 preceding retirement observations cover root generations 1–284
on reused ASID 18, with the same principal and no forced retirements. The
normal atom fixture exits with 1220 released blocks, zero remaining blocks,
2013409 bytes of requested heap peak and 1264 bytes of sampled stack use.
These are fixture observations, not full-VM resource bounds.

Read-only inspection after QEMU stops verifies all 309 persisted payloads,
disjoint allocations and the exact reachable bitmap, leaving 24125 free
512-byte blocks. All 305 staged executable payloads match their signed image
hashes; four objects contain runtime store state. Four serial-observation and
seven rolling-deployment host tests also pass. The manifest verifies 224
repository input hashes and records hashes for 111 evidence files, preserving
the failed export separately from the passing export and guest runs.

The [initial export](../../plans/evidence/erts-atom-core/failed-export.json) stopped
before guest execution because its archive omitted the complete message module
providing the actual static factory initializer. The omission-control inventory
caught the absent provider. Its original stdout, command, partial result, qualifier
and patch are retained separately. The correction adds the real object to both
the Make target and archive and repeats qualification in a fresh export.

The campaign preselects a 112 MiB disk: the previous 96 MiB image had only 8252
free 512-byte blocks, insufficient for fifteen additional executable images.
Production defaults, extent selection and persistent format are unchanged. The
existing 256-slot/CQ policy, 5000 ms sample age, 180-second boot and original
60-second transition-plus-fixture deadlines remain unchanged. No kernel,
service, Rust ownership or runtime ABI changes are included.

Successive signed generations of `c-runtime-campaign` use the existing receipt-
owned agent and immutable cache. Each successor requires a preceding exact-root/
principal kernel retirement completion observation. These are controlled-fixture
observations; the real owner independently enforces retirement before launch.
The final owner stays with the agent until guest shutdown. This qualifies a
sequential workload, not 285 concurrently desired domains; ordinary principal-
scoped adaptive heap history is shared.

The [guest result](../../plans/evidence/erts-atom-core/guest-result.json),
[configure result](../../plans/evidence/erts-atom-core/configure-result.json),
[disk inspection](../../plans/evidence/erts-atom-core/disk-inspection.json) and
[reproduction](../../plans/evidence/erts-atom-core/reproduction.json) retain
artifact identities and diagnostics.

Success emits INFO `erts.startup.atoms`; independent capture and file/network
sinks remain open. The [contract](../../reference/erts-atom-core.md) and
[acceptance](../../plans/erlang-m5-atom-core.md) retain scope. Export/record/module/
registration initialization and message pools are next. General factory growth/
cleanup, managed atom creation, interpreter/BEAM execution, managed scheduling
and orderly OTP shutdown remain open.
