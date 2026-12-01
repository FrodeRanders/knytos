# Native ERTS filename policy and process-index startup

2026-12-01, based on `525a13218b6209a38453ba208fb1e34778f106aa` plus source
and artifact identities in the [manifest](../../plans/evidence/erts-process-core/summary.json).

The native `erl_init` now shares its next actual constructors with a guarded
qualification entry: common filename policy and process setup. The latter
constructs the real index locks, process TSE exit callback, process-list pool
and empty nonlegacy table. Scheduling, live processes and atom tables remain
unstarted.

## Constructor and ownership boundary

The complete VM foundation must be ready before entry. Preflight rejects
reentry, workers, missing prerequisites, out-of-range sizes and legacy mode
before constructor mutation. Core, process and index-lock phases record the
entered work; table phases distinguish rwmutex entry, accepted rwmutex,
accepted allocation and completed layout. Every accepted mutex, callback, pool,
table and original graph remains runtime-owned through terminal rejection.
No partial destruction, replay or finalizers are authorized.

Native filenames default to UTF-8 rather than inference from Unix locale
variables. An explicit Latin-1 override and the original warning/printable
choices remain startup settings. Invalid or late setters abort before mutation.
The real constructor freezes these fields before release/acquire publication.
This defines VM startup policy, not file access or filename conversion support.

The positive fixtures request 1025 and 1024 slots, obtaining actual 2048- and
1024-slot tables. They verify every null entry, the complete free-ID permutation,
invalid-element metadata, read lock, first/last index locks and zero counters.
The actual 1024 mutexes, process cleanup handler and 200-block process-list pool
are observed from constructed state. The upstream reported table size is not
its full allocator charge. An unknown CPU count (-1) preserves the upstream
conservative lock policy; no CPU discovery is supplied.

One native worker reads the published state and returns through the actual
process TSE cleanup callback. A diagnostic increment in that callback, exact
join and unchanged idle constructor state qualify this boundary. Private event
borrows end at join. No process record is inserted, removed or assigned an ID,
and no managed participant or progress event is substituted.

| Cases | Qualification boundary |
| --- | --- |
| 287–288 | Default UTF-8 and explicit Latin-1 policy; 2048/1024 empty table, free IDs, real callback and exact join |
| 289–290 | Repeat and worker rejection; worker retains its TSE and exact ASID abort witness |
| 291 | Last index mutex rejects, retaining 1023 earlier mutexes |
| 292 | Exit-handler admission rejects after all 1024 locks |
| 293 | Real process-list pool allocation boundary rejects after callback publication |
| 294–295 | Table rwmutex and backing boundaries reject, retaining pool and earlier state |
| 296–297 | Missing foundation and combined out-of-range/legacy profile reject before construction |
| 298–299 | Late printable-policy and invalid filename-policy mutation reject before changing fields |

Allocation injections reject at the actual separately linked statusless
allocator boundary before new admission. They do not simulate physical heap
exhaustion or a partly freed table. Unchanged C ABI heap counters omit internal
ERTS carrier suballocations and do not prove physical domain retirement.

## Qualification

Complete touched modules and fixture compile under strict warnings. Nonnative
preprocessing preserves the pinned source branches. The retained unwrapped
consumer links actual providers, with no strong imports and only the existing
optional weak getentropy probe. Seven omissions remove all archive copies of
each selected process, lock, table, filename, coordinator, pool or mutex provider.

The focused guest passed all 24 fixtures and three controls. The final unfiltered
guest passed all 225 fixtures and three controls against the same export.
Read-only inspection verifies all 252 payload hashes, disjoint allocations and
the exact reachable bitmap, leaving 21397 free 512-byte blocks. Each positive
case observed one actual process TSE cleanup callback, joined its worker and
exited with 1201 released C heap blocks, zero remaining and a 1420844-byte heap
peak. Sampled startup stacks were 864 and 880 bytes. These observations do not
qualify physical domain retirement. Four serial-observation host tests pass.
The manifest verifies 206 input identities and 94 retained evidence files.

The unfiltered campaign retains the explicit 80 MiB disk, 256 deployment slots,
existing ordinary/total CQ policy, 5000 ms sample age, 180-second boot and
60-second per-case deadlines. Production defaults, object-store format, kernel,
Rust ownership implementation and runtime ABI are unchanged.

The [guest result](../../plans/evidence/erts-process-core/guest-result.json),
[configure result](../../plans/evidence/erts-process-core/configure-result.json),
[disk inspection](../../plans/evidence/erts-process-core/disk-inspection.json) and
[reproduction](../../plans/evidence/erts-process-core/reproduction.json) retain
acceptance evidence, including separate presigning and signed ELF identities.

Success emits INFO `erts.startup.process`. Independent capture and file/network
sinks remain open. The [contract](../../reference/erts-process-core.md),
[step](../../plans/erlang-m5-process-core.md) and existing C18 row retain scope.
Live process/table operations, schedulers and managed registration, atom tables,
periodic correction/refresh, full VM/BEAM execution and the native orderly
shutdown bridge remain open.
