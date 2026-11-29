# Native worker capacity for the ERTS cohort

2026-11-29, based on `c37a05bb` plus the source and artifact identities in the
[manifest](../../plans/evidence/erts-worker-capacity/summary.json).

The unfiltered M5 campaign passes **166 signed fixtures and three negative
controls**. The complete worker-libc campaign passes **32 fixtures and three
controls**. The synchronization campaign passes 30 fixtures and three controls.
The focused capacity run passes all 15 fixtures and three controls.
The AArch64 kernel regression boot completes all 17 registered deferred tests, and
95 runtime/C ABI host tests plus four serial-observation tests pass.
All **193 persisted payloads**, disjoint allocations and the exact reachable
bitmap verify on the existing explicit 48 MiB disk, leaving
**8170 free 512-byte blocks**.

The native profile now supports startup plus seven workers, enough participant
storage for the selected six-slot ERTS profile. Seven workers execute after
actual common allocator/I/O/progress/late initialization. No managed ERTS
participant is registered. Full VM boot and BEAM execution remain open.

## Queue and participant admission

The loader provides eight private completion queues in addition to CQ zero.
Private CQ one belongs to startup; worker slot seven uses private CQ eight.
The same loader constant controls virtual-range exclusion, image-page admission,
actual ring mapping, kernel queue creation and trusted launch publication.
The C ELF checker excludes the enlarged range too.

Every loaded domain now requires four additional user ring pages (16 KiB) and
four additional queue metadata/storage bundles. Existing image and completion
accounts admit them against the captured domain/principal, retain charges
through partial construction and release only through existing confirmed
cleanup. No resource-policy ceiling or capability publication path changes.
Kernel regression probes cover last-queue ELF overlap rejection, aggregate
image accounting, partial mapping/launch rejection, ordinary queue exhaustion,
reserved platform headroom and exact recovery after loaded-domain cleanup.

The C runtime caps its seven slots by the trusted launch's actual CQ grant.
`knytos_thread_slot_capacity()` reports queue-backed storage capacity, not
reserved kernel threads or stacks. Submission remains fallible. Runtime TSD,
errno cells and reader records use the shared participant bound; the ethread
roster, names and event allocator guards now cover eight participants.
A compile-time Rust assertion prevents outgrowing the byte waiter bitmap.
The fixture's nine-thread signed limit allows one retirement-headroom slot;
it executes at most eight participants, rather than assuming that join has
already reclaimed physical stack backing.

## Worker ownership and failure coverage

| Case | Observed boundary |
| --- | --- |
| 237 | Seven concurrent workers, eight TSEs, highest-bit condition broadcast, separate errno/TSD, high-slot event wake, exact joins, highest-slot generation reuse and fresh per-worker state |
| 238 | Real kernel rejection using an invalid LP on the seventh submission; unchanged output, prior six workers and original logical allocator bytes; successful subsequent creation |
| 239 | Injected C-boundary join observation rejection; unchanged result, retained name/record and full-roster admission fence until exact join succeeds |
| 240 | Event preparation fails after worker seven is accepted; unaccepted event context/node bytes roll back, the existing six-worker/startup prefix and payloads remain, then domain abort without finalizers |

The high-slot TSE stays borrowed until main's producer call returns. A separate
caller-owned gate then ends that borrow before worker exit and native TSD
cleanup. Payloads remain retained through exact join. On successful completion,
standard-allocator logical bytes return to the pre-worker value; normal C
shutdown releases 168 retained plain-heap blocks with zero remaining.
Standalone thread/detached fixtures 43 and 44 now fill all seven slots and
exercise their existing generation/destructor/drain assertions at that bound.

Case 239 qualifies the enclosing ethread record under an injected observation
rejection; it does not exercise native kernel waiter-admission rejection or
create a new native-handle cleanup proof. Submission rejection is unstarted;
case 240 is accepted and terminal. Exact join, zero logical blocks and observer
results supply no physical retirement, arbitrary caller/IRQ cleanup, managed
grace-period or coordinated runtime-halt authority.

Success uses checked INFO `erts.startup.workers`; this campaign observes three
such records. All logs still flow through the console. Independent capture,
per-source files and authenticated network export remain in the
[logging plan](../../plans/userspace-logging.md).

## Initial failures and passing repeats

The first kernel run passed loader admission, then failed at the completion
budget fixture's old `+ 5` queue expectation: observed total 1561 versus expected
1557. The production loader had installed nine queues. The
[original source](../../plans/evidence/erts-worker-capacity/failed-kernel-completion.rs),
[serial](../../plans/evidence/erts-worker-capacity/failed-kernel-serial.log),
[artifact identities](../../plans/evidence/erts-worker-capacity/failed-kernel-identities.json)
and automatic diagnostic records remain separate from the passing repeat.

The first worker-libc build also exposed a missing real `ethr_make_ts_event__`
provider link in standalone fixtures that embed the thread backend. The
[failed link](../../plans/evidence/erts-worker-capacity/failed-legacy-c-erts-thread-build.txt)
and [runner](../../plans/evidence/erts-worker-capacity/failed-legacy-runner.py)
are retained; no guest launched. The runner now builds and links the actual
TSE provider archive for the affected embedded-backend families. The passing
worker-libc and synchronization campaigns use that provider; no success stub
is supplied. The earlier passing focus is retained separately, and the
unfiltered M5 run uses the final runner with the same immutable native export.

The assertion now derives its count from `1 + SHARD_CQ_COUNT`. The passing
repeat keeps the same SMP, admission policy and 180-second deadline, confirms
queue recovery and completes every registered deferred test. The original
failure is not counted as passing or hidden by a selected kernel test run.
Final review moved the new CQ-overlap probe after the existing header-count
control so that the latter still starts with an otherwise valid ELF. The
final same-profile kernel repeat passes; its prior passing run remains separate.

## Reproduction and remaining gates

[Commands](../../plans/evidence/erts-worker-capacity/reproduction.json),
[configure result](../../plans/evidence/erts-worker-capacity/configure-result.json),
[full guest result](../../plans/evidence/erts-worker-capacity/guest-result.json),
[worker-libc result](../../plans/evidence/erts-worker-capacity/legacy-result.json),
[kernel serial](../../plans/evidence/erts-worker-capacity/kernel-serial.txt) and
[disk inspection](../../plans/evidence/erts-worker-capacity/disk-inspection.json)
retain the acceptance evidence. Build-manifest hashes identify presigning ELFs;
the manifest separately records the executed signed ELF hashes. The full
campaign uses one guest and the same frozen native export as the focused run.
Disk headroom was selected before launch from the previous exact inspection;
there is no extent-format change, split campaign or quota increase.
Clock sample age remains 5000 ms, case observation 60 seconds and boot 180 seconds.

The [current step](../../plans/erlang-m5-worker-capacity.md) and existing C18
owner-family row record this scope. Remaining work includes native platform
startup hooks, actual managed participants and scheduler records, initialized
time supervision and refresh, managed pollers/driver dispatch, whole emulator
link/boot, authenticated BEAM modules and coordinated shutdown.
