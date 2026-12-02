# Native empty catch and code-range storage

2026-12-02 (Europe/Stockholm; guest records use UTC), based on `21922a7d`
plus source and artifact identities in the
[manifest](../../plans/evidence/erts-code-storage/summary.json).

Signed native fixtures execute the actual `init_load` constructor and its real
catch/range providers after BIF metadata. The complete loader, catches and ranges
modules compile; this step initializes empty storage. It does not initialize the
interpreter, parse/load a module or execute BEAM instructions.

## Constructors and retained graph

Startup/prerequisite validation and the attempt fence precede mutation. Phase 1
constructs three catch pools sharing the actual 1024-slot vector; phase 2
initializes three empty range sets and allocates the actual eight-pointer
crash-dump literal scratch vector; phase 3 publishes readiness. Snapshots expose
completed prefixes without reading uninitialized catch or scratch entries.

Empty native range lookup returns before arithmetic on the null array. Startup
and a worker use actual function-info and function-address lookup, then the pure
current-MFA setter borrows caller metadata synchronously. Probe bytes are ordinary
data, never registered or executed as code. Active and staging catch reads reject
index zero because no entry has been initialized, even though vector capacity
is 1024. All eight staging/population/deletion/purge entry points reject before
mutation; invalid supplied arguments are never dereferenced.

Allocation rejection retains the complete original constructor graph. Literal
scratch rejection happens after the catch vector and all three empty range sets
are accepted. Repeated, worker, missing-prerequisite and direct child entry
reject before new work. Worker rejection retains a busy TSE, original pending
timer and containing join owner through domain abort. No C finalizer, partial
cleanup or replay is added. Normal worker borrows end at exact join before
ordinary C termination disposes retained plain backing through its existing
list; this does not qualify generic loader/code/literal retirement.

| Cases | Qualification boundary |
| --- | --- |
| 406 | Actual empty constructors, scalar snapshots, startup/worker absent lookups and exact join |
| 407–409 | Repeat, worker and missing-BIF prerequisite rejection |
| 410–411 | Catch allocation and later literal scratch allocation rejection |
| 412–413 | Direct catch/range constructor ordering rejection |
| 414–417 | Catch staging start/end, insertion and module deletion rejection |
| 418–421 | Range staging start/end, update and removal rejection |
| 422–423 | Empty active/staging catch-slot rejection before uninitialized reads |

## Qualification

All three complete modules and the fixture compile with strict warnings.
Nonnative preprocessing preserves pinned behavior. An unwrapped consumer links
actual initialization and lookup without strong imports; only optional weak
getentropy remains. Six provider omissions remove all copies of the loader,
catch, range, startup, allocator or atom provider before requiring rejection.

The first focused run passes ten predecessors, then its first code-storage
fixture aborts during clock initialization before entering `init_load`. Its
signed descriptor has zero grants: the runner omitted the new group from its
existing `time=call` selection. No expected fixture marker arrives before the
original deadline. This is a harness-authority defect; unauthorized clock access
correctly rejects. The corrected selection supplies the existing signed grant
and repeats in a fresh guest, preserving all 152 exported ERTS input identities
and the original deadlines. The
[failed result](../../plans/evidence/erts-code-storage/failed-guest-result.json),
[serial](../../plans/evidence/erts-code-storage/failed-guest-serial.txt),
[descriptor](../../plans/evidence/erts-code-storage/failed-regular-descriptor.txt),
[runner](../../plans/evidence/erts-code-storage/failed-runner.py) and
[disposition](../../plans/evidence/erts-code-storage/failed-qualification.json)
remain separate from the corrected repeat.

A separate retained `init_emulator` consumer still fails linkage with 106
unresolved symbols. Against the same export without the storage archive it has
110: this increment supplies `beam_catches_car`, `erts_find_function_from_pc`,
`erts_lookup_function_info` and `erts_set_current_function`, with no new
first-level undefined symbols. These counts describe the current dependency
inventory, not readiness or the complete transitive work remaining. The BIF
dispatch and broader opcode-handler providers remain unresolved. The
[probe result](../../plans/evidence/erts-code-storage/interpreter-probe-result.json)
and captured commands/diagnostics preserve this open boundary separately from
the passing constructor qualification.

The corrected focused run passes 29 fixtures and three controls. The fresh
full SMP=2 guest passes all 349 fixtures and three controls, including all
18 new cases. Its 348 preceding retirement observations cover root generations
1–348 on reused ASID 18, with the same principal and no forced retirements.
The normal code-storage fixture exits with 1232 released blocks,
0 remaining blocks, 2507413 bytes of requested heap peak and
1584 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 373 persisted
payloads, disjoint allocations and the exact reachable bitmap, leaving
44482 free 512-byte blocks. All 369 staged executable payloads
match their signed image hashes; 4 objects contain runtime store
state. Four serial-observation and seven rolling-deployment host tests also
pass. The manifest verifies 245 repository input hashes and records
hashes for 133 evidence files, covering the export, failed and corrected focused guests, full guest and
unresolved interpreter dependency probe.

The campaign preselects 160 MiB for eighteen additional fixtures: the preceding
144 MiB campaign left 32242 free 512-byte blocks. Existing 256-slot/CQ policy,
5000 ms clock sample age, 180-second boot and original 60-second
transition-plus-fixture deadlines remain. Production defaults, object-store
format and allocation policy are unchanged. No kernel, service, Rust ownership,
syscall or runtime ABI changes are included.

Successive signed generations use the real receipt-owned deployment agent and
require preceding exact-root/principal reclamation observations. Logs and C exit
do not supply retirement authority. The final owner stays with the agent until
guest shutdown. This qualifies a sequential workload, not concurrently desired
domains or full native ERTS shutdown.

See the [guest result](../../plans/evidence/erts-code-storage/guest-result.json),
[configure result](../../plans/evidence/erts-code-storage/configure-result.json),
[disk inspection](../../plans/evidence/erts-code-storage/disk-inspection.json),
[reproduction](../../plans/evidence/erts-code-storage/reproduction.json),
[contract](../../reference/erts-code-storage.md) and
[acceptance](../../plans/erlang-m5-code-storage.md).

INFO `erts.code.storage` uses the common console; independent capture and sinks
remain open. Active code staging/loading/purging, interpreter/BEAM execution,
managed scheduling and orderly OTP shutdown remain open.
