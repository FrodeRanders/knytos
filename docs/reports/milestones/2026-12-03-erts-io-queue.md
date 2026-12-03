# Transactional native binary I/O queues

2026-12-03 (Europe/Stockholm; guest records use UTC), based on `a65f4928`
plus source and artifact identities in the
[manifest](../../plans/evidence/erts-io-queue/summary.json).

Signed native fixtures execute the actual binary I/O queue in normal and driver
representations. The complete provider has shared append/prepend corrections and
native ordinary-binary/span validation. No Port, NIF callback, descriptor,
transport or interpreter runs.

## Defects and complete preparation

The complete original pinned provider is retained in two native controls:

| Original operation | Observed defect |
| --- | --- |
| Normal-mode prepend of an unowned byte vector | Returns success with null backing and a null payload pointer |
| Driver-mode append, rejecting its second copied binary | Returns `-1` after publishing a prefix: vector bytes total 10 while queue bytes report 8 |

The first control uses a deliberately zeroed, unowned vector slot and observes
metadata only, never dereferencing the invalid payload. The second keeps the
entire partial queue owner and explicitly clears it after recording the mismatch;
it does not retry the ambiguous operation. Both use the complete original module,
not a substitute queue implementation. Source inspection additionally shows
driver-mode prepend writing its payload pointer into the old head slot before
decrementing. The corrected driver-mode stream checks exercise the replacement;
that additional old-path observation is source-derived, not a third native
counterexample run.

Corrected append/prepend first capture input elements and prepare every new
binary and capacity vector in one `PreparedIOQueue`. Recoverable allocation
rejection releases only unpublished preparation, preserving the original queue,
its references and caller-owned input. Five elements remain inline; larger
snapshots use checked fallible storage. Capacity publication and owner/reference
moves happen only after all fallible preparation succeeds. Existing backing
stays live through replacement of its vector metadata.

Capturing input before growth also supports self-aliased queue peeks. Old peek
vectors expire at mutation and are reobserved afterwards; no stale peek is read.
Byte totals, skip bounds, size addition and capacity/allocation arithmetic are
checked before copying. Native mode admits ordinary binary flags and matching
payload spans only. These are valid-C-storage preconditions, not arbitrary-pointer
validation or admission classification. The correction deliberately changes the
shared nonnative source; a complete nonnative runtime is not qualified here.

Actual normal/driver allocators, refcounts, peeks, partial/full drains and clear
execute. A live census compares every queued occurrence and the original owner
with actual atomic refcounts. Complete drain leaves capacity owned; clear consumes
it once. All preparation failure stages verify unchanged queue/input and zero
unpublished owners before one fresh retry. Worker handoff ends at exact join;
terminal worker abort retains accepted binary/vector owners, input borrows, a busy
TSE, join owner and pending timer through domain termination without finalizers.

| Cases | Qualification boundary |
| --- | --- |
| 433 | Both modes, skip/zero vectors, growth/moves, aliased peeks, drains, reference census, worker handoff and consuming clear |
| 434–437 | Append/prepend first/second capacity-vector rejection |
| 438–439 | Append/prepend dynamic input-snapshot rejection |
| 440–443 | Append/prepend first/second copied-binary rejection |
| 444–445 | Capacity rejection after copied owners are accepted privately |
| 446 | Malformed sizes/counts/spans, consumed queue and synthetic byte-counter boundary rejection |
| 447–448 | Worker rejection with confirmed rollback/retry, and terminal accepted-owner retention |
| 449–450 | Complete original-provider prepend and partial-append counterexamples |

## Qualification

Corrected and original complete providers and the fixture compile with strict
warnings. An unwrapped retained consumer links without strong imports; only
optional weak getentropy remains. Five provider omissions remove every copy of
the queue, real driver-binary, allocator, atom or startup provider before requiring
rejection. Exact reapplication of the declared patch reconstructs both the
[corrected complete source](../../plans/evidence/erts-io-queue/source-rebuild-corrected.c)
and Make template; the
[reconstruction](../../plans/evidence/erts-io-queue/source-rebuild-result.json)
records their before/after hashes.

The retained `init_emulator` consumer still fails linkage with 79 unresolved
symbols, against 81 without this archive in the same export. The queue supplies
`erts_ioq_clear` and `erts_ioq_size` without adding first-level undefined symbols.
This inventories dependencies; it does not qualify interpreter entry or active
Port cleanup. The
[probe result](../../plans/evidence/erts-io-queue/interpreter-probe-result.json)
and captured commands/diagnostics preserve that open boundary.

The focused run passes 29 fixtures and three controls. The fresh
full SMP=2 guest passes all 376 fixtures and three controls, including all
18 new cases. Its 375 preceding retirement observations cover root generations
1–375 on reused ASID 18, with the same principal and no forced retirements.
The normal I/O queue fixture exits with 1232 released blocks,
0 remaining blocks, 2507413 bytes of requested heap peak and
3280 bytes of sampled stack use.

Read-only inspection after QEMU stops verifies all 400 persisted
payloads, disjoint allocations and the exact reachable bitmap, leaving
65731 free 512-byte blocks. All 396 staged executable payloads
match their signed image hashes; 4 objects contain runtime store
state. Four serial-observation and seven rolling-deployment host tests also
pass. The manifest verifies 251 repository input hashes and records
hashes for 129 evidence files, covering the export, focused guest, full guest and
unresolved interpreter dependency probe.

The campaign preselects 192 MiB because the preceding 160 MiB run left 21381
free 512-byte blocks. Existing 256-slot/CQ policy, signed time grant, 5000 ms clock
sample age, 180-second boot and original 60-second transition-plus-fixture
deadlines remain. Production defaults, object-store format and allocation policy
are unchanged. No kernel, service, Rust ownership, syscall or runtime ABI changes
are included. Typed allocation observations qualify local preparation disposal;
they do not prove physical carrier release or full-VM memory bounds.

Successive signed generations use the real receipt-owned deployment agent and
require preceding exact-root/principal reclamation observations. Logs, byte counts
and C exit do not supply retirement authority. The final owner stays with the
agent until guest shutdown. This qualifies a sequential workload, not concurrently
desired domains or full native ERTS shutdown.

See the [guest result](../../plans/evidence/erts-io-queue/guest-result.json),
[configure result](../../plans/evidence/erts-io-queue/configure-result.json),
[disk inspection](../../plans/evidence/erts-io-queue/disk-inspection.json),
[reproduction](../../plans/evidence/erts-io-queue/reproduction.json),
[contract](../../reference/erts-io-queue.md) and
[acceptance](../../plans/erlang-m5-io-queue.md).

INFO `erts.ioq` and two `erts.ioq.control` records use the common console;
independent capture and sinks remain open. Iodata conversion, active Port/NIF
execution, transport readiness, general magic-binary cleanup, interpreter/BEAM
execution, managed scheduling and orderly OTP shutdown remain open.
