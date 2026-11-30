# Integrated native ERTS early startup

2026-11-30, based on `4cf005d7adc94bb26c84e624a51addf5f01b9670` plus the
source and artifact identities in the
[manifest](../../plans/evidence/erts-early-init/summary.json).

The fixed native `early_init` now returns after the real allocator/errno,
check-I/O, progress/queue/utils, late-thread, system-argument/environment and
platform constructors, followed by upstream ETS/distribution defaults.
`erl_start` and the qualification entry call that same native function. This
integrates the reviewed native path; it does not execute the entire nonnative
startup body, register managed participants or boot the official VM.

## Argument lifetime and accepted startup graph

The exact reviewed 29-token profile is validated before mutation. The coordinator
then replaces caller string pointers with immutable static profile pointers.
Both actual common parsers mutate the same caller-owned slots: allocator
options compact to eleven tokens, I/O options to five. Clearing the trailing
range after each parser preserves the next hook's strict NULL-tail contract.
The real common saved-argument routine owns separate copies. The positive case
overwrites the caller's original string bytes after return and verifies the
retained program-name pointer still refers to canonical static storage.

The native entry publishes phases around actual constructors and retains their
complete containing graph on failure. Component preparation fences remain in
force. Rejection does not replay constructors, destroy a partial graph or run
finalizers. Tests retain original requested heap bytes and blocks at each
injected boundary, plus an accepted pending timer where I/O is available.
Injected rejection precedes the selected provider; it does not simulate actual
heap exhaustion, kernel mapping failure or physical rollback.

CPU discovery remains unavailable (`-ENOTSUP`) and returns unchanged. The fixed
scheduler profile selects one normal scheduler and two dirty schedulers; the
common progress core reserves four managed and two unmanaged slots. The positive
worker balances unmanaged delay/continue references without registration, and
the roster and current progress value remain unchanged across its exact join.
No readiness observation or unchanged value supplies a grace-period or physical
retirement proof.

The tail defaults use actual data definitions from the pinned `erl_db.c` and
`dist.c`. Both whole modules compile and remain byte-identical to the upstream
pin. Section garbage collection retains the required data. Writing these defaults
does not initialize ETS tables or Erlang distribution.

| Case | Qualified observation |
| --- | --- |
| 256 | Integrated return; shared compacted vector and static string lifetime; real timer registration/wait/result/deletion; signed environment read by a worker; balanced unmanaged references and exact join |
| 257 | Reentry retains the ready graph, dirty tail defaults, argument slots and accepted timer |
| 258 | Worker entry rejects before argument access, retaining its TSE/payload and exact ASID abort witness |
| 259 | Altered I/O profile rejects before mutation |
| 260 | Oversized count rejects before vector access |
| 261 | Injected check-I/O boundary rejection retains allocator/errno prefix at phase two |
| 262 | Injected progress boundary rejection retains real I/O graph and pending timer at phase three |
| 263 | Injected ethread late boundary rejection retains progress/queue, topology/counter preparation and pending timer at phase four |
| 264 | Injected platform boundary rejection retains imported signed environment, late-thread graph and pending timer at phase six |
| 265 | Preexisting allocator prefix rejects before integrated argument mutation |

Success emits INFO `erts.startup.early` after timer observation and exact join.
Logs still flow through the common console. Independent capture, per-source
files and network export remain in the [logging plan](../../plans/userspace-logging.md).

## Build controls and qualification record

Whole touched common modules, native profile and fixture compile with strict
warnings. Nonnative preprocessing preserves the original startup/I/O branches.
An unwrapped retained consumer links with no strong imports; the existing weak
`getentropy` probe remains optional. Ten omission controls remove the selected
provider from every archive containing it and require its named unresolved
symbol: ETS data, distribution data, integrated entry, canonical profile,
check-I/O, progress, queue, system arguments, platform initialization and
microstate early initialization.

The first build stopped in the older SDK omission check: the link failed as
expected, but LLD stopped after twenty diagnostics before printing the required
pollset symbol. The [original diagnostic](../../plans/evidence/erts-early-init/prototype-omission-diagnostic-limit.txt)
and [identity/interpretation](../../plans/evidence/erts-early-init/prototype-omission-diagnostic-limit.json)
remain separate. That control now requests all linker diagnostics and still
requires the exact missing pollset provider. The normal linked consumer had
already succeeded; this was a qualification harness failure.

The focused prototype passes **21 fixtures and three controls**, including all
ten new cases. The unfiltered campaign then passes **191 signed fixtures and
three controls** in one fresh guest against the same immutable v2 export. No
source changed between those runs. All **218 persisted payloads**, their hashes,
disjoint allocations and exact reachable bitmap verify, leaving **18429 free
512-byte blocks**. The integrated positive case releases 170 C heap blocks with
zero remaining, peak requested bytes 674799 and sampled stack use 896 bytes.
These are logical C heap and sampled-stack observations, not physical-retirement
proofs.

Four serial-observation host tests pass. Strict whole-module/fixture compilation,
ten new provider-omission controls and all earlier build controls pass. The
[prototype result](../../plans/evidence/erts-early-init/prototype-result.json)
and [serial](../../plans/evidence/erts-early-init/prototype-serial.txt) remain
separate from the complete run. Source checks verify all 194 recorded input
identities against the qualified tree.

The [full guest result](../../plans/evidence/erts-early-init/guest-result.json),
[configure result](../../plans/evidence/erts-early-init/configure-result.json),
[disk inspection](../../plans/evidence/erts-early-init/disk-inspection.json) and
[reproduction commands](../../plans/evidence/erts-early-init/reproduction.json)
retain acceptance evidence. Build manifests identify presigning ELFs; executed
signed ELF hashes are recorded separately. The complete campaign uses one fresh
AArch64 QEMU SMP=2 guest, the existing explicit 64 MiB disk and reviewed 256-slot
policy with 3072 ordinary/4096 total CQs and 6/8 MiB backing. Production defaults,
object-store format and allocation policy remain unchanged. Clock sample age
stays 5000 ms, boot deadline 180 seconds and case deadline 60 seconds.

The [current contract](../../reference/erts-early-startup.md),
[M5 step](../../plans/erlang-m5-early-init.md) and existing C18 row retain scope.
No Rust, kernel or runtime ABI implementation changes are part of this batch.
Remaining gates include actual managed participants and scheduler records,
active queues, time supervision and refresh ownership, finite ERTS deadlines,
managed driver dispatch, remaining emulator initialization, authenticated
preloaded modules, first official BEAM execution and coordinated runtime halt.
