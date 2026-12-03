# Unpublished pseudo-process values

2026-12-03 (Europe/Stockholm; guest records use UTC), based on `ac24c832`
and the source/artifact identities in the
[manifest](../../plans/evidence/erts-process-values/summary.json).

The actual upstream empty-process constructor now supplies a native
pseudo-process for dictionary and BIF helper execution. It retains an invalid
PID and null scheduler data, and leaves the real process index empty. Actual
main-lock calls surround dictionary mutation and exclusive worker handoff.
No runnable Erlang process or interpreter is published.

Actual dictionary BIFs exercise collision chains, growth/shrink, insertion and
replacement, both hash lookup forms and erasure. The actual copier writes
independent plain terms through a static factory. Enumeration uses actual
linked heap fragments when the attached caller-owned heap is full. Exact join
ends worker/result borrows before dictionary erasure, heap detachment and
actual pseudo-process cleanup. Only immediate and ordinary tuple terms occur;
generic off-heap finalization remains unqualified.

The real function predicate records false/error results. The actual length
helper consumes a finite reduction budget, records `TRAP` and continuation
arguments, then resumes when its C caller supplies a new budget. This does not
execute a BEAM trap or managed scheduler. Dictionary GC rejects before collection
or relocation; live-process deletion rejects before its distinct teardown body.

| Cases | Qualification boundary |
| --- | --- |
| 470 | Actual construction, dictionaries/copy, fragments, BIF helpers, worker handoff and consuming cleanup |
| 471–475 | Initial array, growth/shrink reallocation, copy scratch and fragment allocation rejection |
| 476–477 | Put and growth heap exhaustion reject before native dictionary GC |
| 478–479 | Worker accepted-owner retention and growth allocation failure |

Failures retain the complete accepted dictionary/heap/fragment/copy graph,
original backing, locks and pending timer. Growth rejection can follow entry
publication; it is terminal retention, not rollback or retry. Worker abort also
retains busy TSE and join owner without C finalizers. Earlier startup state stays
stable; the normal worker increments only the existing process-TSE exit callback
counter, while the actual process table remains empty.

The first development export passed native compilation and linkage but rejected
its nonnative source-provenance check: a new explanatory comment was outside
the native guard. Moving that comment inside the guard preserves the pinned
nonnative path. No guest ran from that rejected export; its patch and diagnostic
are retained separately from the fresh qualification.

All four complete modules and the fixture compile with strict warnings. An
unwrapped retained consumer links with no strong imports; only optional weak
getentropy remains. Five omission controls remove every copy of the process,
dictionary, operator, guard or process-lock provider before requiring failure.
Nonnative preprocessing preserves all four pinned complete source modules.

The focused guest passes 21 fixtures and three controls. The
fresh full SMP=2 rolling guest passes all 405 fixtures and three
controls, including the ten new cases. Its 404
preceding retirement observations cover exact root generations on reused ASID
18 with principal `0x854daa00ca05d5a7`, without forced retirement or lifecycle
acknowledgement. These are fixture-domain receipts, not full-VM shutdown proof.
The normal process-value fixture exits with 1237 released blocks,
0 remaining blocks, 2508696 bytes of requested
heap peak and 1984 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 429
persisted payloads, disjoint allocations and the exact reachable bitmap,
leaving 19604 free 512-byte blocks. All
425 staged executable payloads match their signed image
hashes; 4 objects contain runtime store state. The
campaign retains its preselected 192 MiB disk: the preceding campaign left
43240 free blocks. The 256-slot/CQ policy, signed time grants, 5000 ms clock
sample age, 180-second boot and original 60-second transition-plus-fixture
deadlines remain unchanged. Production defaults and storage formats are
unchanged.

Four serial-observation and seven rolling-deployment host tests pass. The
manifest verifies 258 repository input hashes and records
hashes for 99 evidence files; the frozen export contains
165 input identities. The development source-provenance rejection is retained separately
in [its record](../../plans/evidence/erts-process-values/development-provenance-failure.json).

The retained `init_emulator` dependency probe still fails linkage with
21 unresolved symbols, against
26 without the new archive in the same
export. It resolves 5 previous names and adds no
new names. The preceding campaign listed 29 unresolved names; three disappear
from this export's baseline because native live-process deletion now rejects
before its body, removing references to `erts_destroy_nfunc`, `erts_erase_dicts`
and `erts_unblock_release_literal_area`. This does not qualify those live-process
destructors or literal/NIF retirement. The five actual new interpreter bindings
are dictionary copying, both dictionary lookup forms, the function predicate and
the trapping-length helper. Dictionary erasure executes separately in the guest.
The [probe](../../plans/evidence/erts-process-values/interpreter-probe-result.json)
retains both expected failures. Dependency counts do not measure interpreter or
managed-scheduler readiness.

INFO `erts.process.values` uses the common console. Independent log capture and
sinks remain open, along with full interpreter/BEAM execution, live process
scheduling, managed tracing, GC/literal/NIF retirement and orderly OTP shutdown.
See the current [contract](../../reference/erts-process-values.md).
