# Native BIF metadata and disabled dynamic loading

2026-12-02 (Europe/Stockholm; guest records use UTC), based on `071d6550`
plus source and artifact identities in the
[manifest](../../plans/evidence/erts-bif-core/summary.json).

Signed native fixtures execute the actual `erts_bif_info_init` and
`erts_ddll_init`, through the same entry used by native `erl_init`. This creates
BIF metadata and nine startup exports; neither BIFs nor trampolines execute as
Erlang code.

## Constructors and retained graph

Actual export allocation creates nine shared external fun literals and binds
each export's three trampoline addresses. MFAs, literal tags, fun headers and
back-pointers match the actual common records. Only code index zero has entries;
the other indices remain empty and interpreter opcodes remain uninitialized.
Native workers use actual export lookup and borrow the original static 17-key
process-info list, then join exactly. Progress, scheduler layout, post-scheduler
and code-foundation snapshots remain unchanged. Updated atom, literal and table
snapshots stay stable through the worker's reads.

Prefix observations distinguish accepted private charged blobs, completed literal
reservations/registrations, initialized records, hash ownership and index entries.
Actual literal growth rejects with a private export and staging/literal locks
retained; first-segment rejection leaves a hash-owned export/lambda with no index
entry. OS tuple growth rejects after common TMP release, while a separately
injected flavor-capacity rejection preserves the accepted common TMP buffer and
its original bytes. These are fixture injections at actual allocator/provider
boundaries, not physical exhaustion or a claim that common code normally passes
an undersized flavor buffer. No partial cleanup or physical replay is added.

The actual OS tuple is `{knytos,native}`. Native kernel-release metadata is
unavailable because no runtime query exists. Initialization publishes an
unavailable marker and the compiled native `system_info(os_version)` branch
raises `notsup`; that query has not executed as a BIF. No C ABI/build version is
substituted for the running kernel release. Informational OS labels confer no
admission classification or attestation.

The complete pinned loader adapter is selected with its original no-DDLL
branches. Native compilation forbids dynamic-loader configuration and omits
only unused bookkeeping. Startup and workers exercise open, symbol/version
lookup, driver/NIF initializer lookup and close: all reject with the actual
no-functionality code, preserve outputs and leave allocation counts unchanged.
No resource is acquired and no dynamic driver/NIF execution is qualified.

| Cases | Qualification boundary |
| --- | --- |
| 378 | Actual trap/literal/key/OS metadata, disabled loader paths, worker reads and exact join |
| 379–381 | Repeat, worker constructor and missing-table prerequisite rejection |
| 382–384 | First export blob, real shared-literal growth and first entry-segment rejection |
| 385–387 | OS atom, TMP allocation and real OS tuple literal-growth rejection |
| 388–389 | Flavor capacity and managed registration rejection |
| 390–391 | Direct BIF-info and DDLL constructor ordering rejection |
| 392–393 | Later startup/worker export creation remains rejected |
| 394 | Actual OS initializer retains its accepted TMP buffer on injected capacity rejection |

## Qualification

Complete common/native modules and the fixture compile with strict warnings.
An unwrapped retained consumer links actual constructors and providers without
strong imports, retaining only the existing optional weak getentropy probe.
Eleven provider controls remove all archive copies of the info, DDLL, OS identity,
disabled loader, export, literal, index, hash, rwmutex, atom or startup provider
before requiring rejection. Nonnative source comparisons preserve pinned behavior.

The focused run passes 28 fixtures and three controls. The fresh
full SMP=2 guest passes all 320 fixtures and three controls, including all
17 new cases. Its 319 preceding retirement observations cover root generations
1–319 on reused ASID 18, with the same principal and no forced retirements.
The normal BIF metadata fixture exits with 1232 released blocks,
0 remaining blocks, 2507413 bytes of requested heap peak and
1616 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 344 persisted
payloads, disjoint allocations and the exact reachable bitmap, leaving
16664 free 512-byte blocks. All 340 staged executable payloads
match their signed image hashes; 4 objects contain runtime store
state. Four serial-observation and seven rolling-deployment host tests also
pass. The manifest verifies 233 repository input hashes and records
hashes for 118 evidence files, covering the export, focused guest and full guest.

C/runtime counters observe the containing heap rather than every ERTS carrier
suballocation. Fixture heap/stack observations do not establish full-VM bounds.

The campaign keeps the 128 MiB disk, existing 256-slot/CQ policy, 5000 ms sample
age, 180-second boot and original 60-second transition-plus-fixture deadlines.
The preceding campaign left 36309 free 512-byte blocks. Production defaults,
extent selection and persistent format are unchanged. No kernel, service,
Rust ownership, syscall or runtime ABI changes are included.

Successive signed generations of `c-runtime-campaign` use the existing receipt-
owned agent and immutable cache. Each successor requires a preceding exact-root/
principal kernel retirement completion observation. These are controlled-fixture
observations; the real owner independently enforces retirement before launch.
The final owner stays with the agent until guest shutdown. This qualifies a
sequential workload, not 320 concurrently desired domains; ordinary principal-
scoped adaptive heap history is shared.

The [guest result](../../plans/evidence/erts-bif-core/guest-result.json),
[configure result](../../plans/evidence/erts-bif-core/configure-result.json),
[disk inspection](../../plans/evidence/erts-bif-core/disk-inspection.json) and
[reproduction](../../plans/evidence/erts-bif-core/reproduction.json) retain
artifact identities and diagnostics.

Success emits INFO `erts.startup.bifs`; independent capture and file/network
sinks remain open. The [contract](../../reference/erts-bif-core.md) and
[acceptance](../../plans/erlang-m5-bif-core.md) retain scope. Runtime kernel-release
observation/query execution, interpreter/BEAM execution, general table mutation,
driver/NIF operation, managed scheduling and orderly OTP shutdown remain open.
