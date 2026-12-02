# Native term hashes, static maps and IOV tail correction

2026-12-02 (Europe/Stockholm; guest records use UTC), based on `bf6b7db3`
plus source and artifact identities in the
[manifest](../../plans/evidence/erts-term-core/summary.json).

Signed native fixtures execute actual portable/internal hashes, bitstring and
static-factory flatmap/HAMT constructors after the existing startup prefix.
Five complete actual modules provide the retained closure. Real arithmetic zero
and I/O/node data providers are retained; port/node table initialization and
resource operations remain unentered. The interpreter is not initialized.

## Defect and ownership

The pinned IOV helper finalizes a gathered tail using its last fragment length
instead of the accumulated length. For `[1,2,3,4,5]`, split 2+3, seed 12345:

| Provider | Flat hash | IOV hash |
| --- | --- | --- |
| Original pinned source | 2893811518 | 1114824099 |
| Corrected source | 2893811518 | 2893811518 |

The one-line `bsz` to `bix` correction is deliberately shared with nonnative
builds. Source provenance verifies precisely this replacement; the four other
modules match the pin. Both exact function bodies execute on the host, and a
native control links the complete original provider. The encoder's
`DFLAG_LOCAL_EXT` caller makes the defect relevant to later external-term work,
but encoder/decoder execution is not qualified. The Knytos persistent format and
extent allocator do not change.

Forty-one portable hash vectors come from host OTP 29 / ERTS 17.0.3, independently
of target OTP 29.1.2. They cover immediate/big numbers, floats including negative
zero, ASCII/UTF-8 atoms, tuples/lists, binaries, unaligned bitstrings, maps around
the flatmap/HAMT boundary, and two deep traversal shapes. Internal/salted hashes
are checked within the native runtime only. Startup and a worker repeat actual
hashes; reversed worker map input preserves the hash. Global snapshots remain
stable through exact join.

One containing experiment retains factories, scratch witnesses, original bytes,
three actual normal binary references, views, worker/events and the timer.
Duplicate rejection consumes factory heap without rewind. Exact join ends all
normal borrows before explicit binary release. Allocator rejection preserves
accepted stacks, resize/map buffers, factory cursors, binary references and
original backing through terminal abort, including worker rejection with a busy
TSE. No finalizer or partial cleanup is added. General factory cleanup and
managed/node/port operations remain open.

| Cases | Qualification boundary |
| --- | --- |
| 395 | 41 portable vectors, native internal hashes, actual static maps, incremental IOV split matrix, worker reads/construction and exact join |
| 396–398 | Portable first-stack/reallocation and internal first-stack rejection |
| 399–400 | Actual unaligned portable/internal hash scratch rejection |
| 401–402 | First map scratch and second map stack allocation rejection with accepted leaf region/buffer retained |
| 403–404 | Static factory capacity and worker map scratch rejection |
| 405 | Complete original IOV provider reproduces the counterexample |

The incremental matrix covers eleven lengths, seven soft work budgets and every
split with empty vectors. Twelve-byte rounding permits work even at budget zero;
no strict latency/readiness claim is made. Partial state stays owned through
completion and is not replayed afterwards.

## Qualification

All five complete modules and the fixture compile with strict warnings. An
unwrapped consumer links without strong imports; only optional weak getentropy
remains. Ten provider omissions remove every archive copy before requiring the
expected unresolved actual provider.

The first focused run passes thirteen predecessors, then case 398 fails: its
portable-depth term does not spill the internal traversal's stack, so the
allocation injection never fires. The function returns, the fixture deliberately
aborts without its pass marker, and the original deadline expires. This is a
fixture-input defect. The corrected fixture adds a separate deep tuple comb with
a boxed pending sibling at each level, also checked by the independent oracle.
The [failed result](../../plans/evidence/erts-term-core/failed-guest-result.json),
[serial capture](../../plans/evidence/erts-term-core/failed-guest-serial.txt),
[frozen fixture](../../plans/evidence/erts-term-core/failed-fixture.c) and
[disposition](../../plans/evidence/erts-term-core/failed-qualification.json)
remain separate from the fresh passing repeat. Deadlines are unchanged.

The fresh focused run passes 22 fixtures and three controls. The fresh full
SMP=2 guest passes all 331 fixtures and three controls, including eleven new
cases. Its 330 preceding retirement observations cover root generations 1–330
on reused ASID 18, with the same principal and no forced retirements. The normal
term fixture exits with 1232 released blocks, 0 remaining blocks,
2507413 bytes of requested heap peak and 1344 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 355 persisted payloads,
disjoint allocations and the exact reachable bitmap, leaving 32242 free
512-byte blocks. All 351 staged executable payloads match their signed
image hashes; 4 objects contain runtime store state. Four serial-observation
and seven rolling-deployment host tests also pass. The manifest verifies
241 repository input hashes and records hashes for 123 evidence files,
covering the frozen export, independent oracle, host counterexample, failed
focused run, corrected focused run and full guest.

C/runtime counters observe containing heap backing rather than every ERTS
carrier suballocation. Fixture heap/stack observations do not establish full-VM
bounds.

The campaign preselects 144 MiB because the preceding 128 MiB campaign left
16664 free 512-byte blocks. Existing 256-slot/CQ policy, 5000 ms clock sample age,
180-second boot and original 60-second transition-plus-fixture deadlines remain.
Production defaults and persistent allocation policy are unchanged. No kernel,
service, Rust ownership, syscall or runtime ABI changes are included.

Successive signed generations use the existing receipt-owned deployment agent.
Each successor requires preceding exact-root/principal reclamation observation;
logs and C exit do not supply retirement authority. The final owner stays with
the agent until guest shutdown. This qualifies a sequential workload, not
concurrently desired domains or full native ERTS shutdown.

See the [guest result](../../plans/evidence/erts-term-core/guest-result.json),
[configure result](../../plans/evidence/erts-term-core/configure-result.json),
[disk inspection](../../plans/evidence/erts-term-core/disk-inspection.json),
[reproduction](../../plans/evidence/erts-term-core/reproduction.json),
[contract](../../reference/erts-term-core.md) and
[acceptance](../../plans/erlang-m5-term-core.md).

INFO `erts.terms` and `erts.terms.control` use the common console; independent
capture and sinks remain open. Interpreter initialization/BEAM execution, managed
scheduling, general factory cleanup and orderly OTP shutdown remain open.
