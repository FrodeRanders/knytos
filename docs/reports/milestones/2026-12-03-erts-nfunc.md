# M5 inactive native-function wrapper qualification — 2026-12-03

The complete actual `erl_nfunc_sched.c` and `erl_process.c` now qualify allocation,
reuse, replacement and destruction of unused wrappers on a real unpublished
Process. The shared constructor initializes the NIF-owner field to NULL before
PSD publication. The original upstream scheduling path normally initializes that
field on first use; native preparation and cancellation before scheduling need
it initialized earlier. This is a shared behavior correction, without whole
nonnative-runtime qualification.

Native arity gates reject invalid capacities before allocation or reuse.
Replacement prepares and publishes the new wrapper before releasing the old one.
Destruction detaches its PSD slot before plain release. Active/NIF owners reject
before detachment; those guards are source-reviewed without synthetic active
state. Actual inactive rootset/range helpers exclude unscheduled fields. Native
scheduling rejects before scheduler/register/instruction access.

Lazy PSD publication can reject after accepting a new wrapper. One complete
operation retains that unpublished candidate, old Process/PSD state, allocation
backing, main lock and worker/TSE/join/timer borrows through terminal abort.
Witness pointers are borrowed observations and never reconstructed release
owners. Native empty-process cleanup validates every PSD slot before existing
teardown, rejects live values and detaches/frees only empty unpublished PSD under
exclusive lifetime access. Exact joins end normal worker borrows before wrapper,
PSD and Process-lock cleanup. Generic PSD/NIF, managed and physical retirement
remain outside this qualification.

The complete pinned original provider is compiled with three entry-point renames.
Its real allocator body leaves poisoned NIF-owner bytes unchanged. The control
observes only character bytes and the initialized unused/capacity markers, then
explicitly repairs the unused owner under the real main lock and invokes the
corrected destructor. It neither dereferences the poison nor executes original
NIF cleanup. The corrected provider sets NULL despite the same poisoning.

Eleven new cases cover zero/MAX_ARG construction, reuse, replacement, exact
worker handoff and cleanup; first wrapper, late PSD and growth allocation faults;
invalid arities, unsupported scheduling, live-PSD cleanup rejection, worker
allocation/terminal retention and the original initialization control.

The complete corrected providers, pinned original provider and fixture compile
with strict warnings. A retained wrapper/Process/metadata consumer links with no
strong imports; only optional weak getentropy remains. Five omission controls
remove every copy of the native-function, Process, allocator, atom or code-loader
provider and require failure. Exact
[reconstruction](../../plans/evidence/erts-nfunc/source-rebuild-result.json)
reapplies the declared patch to reproduce both complete sources, header and Make
template. The native Process/header extension preserves nonnative preprocessing;
the constructor's shared NIF-owner initialization is intentionally changed.

The focused SMP=2 rolling guest passes 22 fixtures and three
controls. The fresh full rolling guest passes all 454 fixtures
and three controls, including eleven new cases. Its
453 preceding exact-root retirement observations
cover successive generations on reused ASID 18 and principal
`0x854daa00ca05d5a7`, without forced retirement or lifecycle acknowledgement.
These are fixture-domain receipts, not full-VM shutdown proof. The normal wrapper
fixture exits with 1239 released blocks,
0 remaining blocks, 2508902 bytes of requested
heap peak and 1984 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 478
persisted payloads, disjoint allocations and the exact reachable bitmap,
leaving 83591 free 512-byte blocks. All
474 staged executable payloads match their signed image
hashes; 4 objects contain runtime store state. The
campaign retains its preselected 256 MiB disk; the preceding campaign left
98474 free blocks. The 256-slot/CQ policy, signed time grants, 5000 ms clock sample
age, 180-second boot and original 60-second transition-plus-fixture deadlines
remain unchanged. Production defaults and storage formats are unchanged.

Four serial-observation and seven rolling-deployment host tests pass. The
manifest verifies 274 repository input hashes and records
111 evidence-file hashes; the frozen export contains 181
input identities.

The retained `init_emulator` dependency probe still fails linkage with
9 unresolved symbols, against
10 without the new archive in the same
export. The single resolved name is `erts_nfunc_schedule`, now an explicit native
rejection gate; no names are added. This does not qualify scheduling or interpreter
readiness. The [probe](../../plans/evidence/erts-nfunc/interpreter-probe-result.json)
retains both commands and expected failure diagnostics.

The [contract](../../reference/erts-nfunc.md),
[manifest](../../plans/evidence/erts-nfunc/summary.json) and
[reproduction commands](../../plans/evidence/erts-nfunc/reproduction.json) retain
scope, artifact identities and diagnostics. INFO `erts.nfunc` and
`erts.nfunc.control` preserve severity/log-ID common-console framing. Independent
log sinks, active BIF/NIF and dirty scheduling, managed Process/GC ownership,
full interpreter/BEAM boot and orderly OTP shutdown remain open.
