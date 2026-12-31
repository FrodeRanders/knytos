# Restricted AML callback checkpoint

Date: 2026-12-30. Base commit: `d0fc79ab702b99876be76ddee42f2f8fe72dd0c5`,
with the uncommitted resource/routing, namespace and freestanding-core work.
The [accepted manifest](evidence/2026-12-30-aml-adapter/final/results.json)
identifies every runner, adapter, interface, policy, fixture and engine-patch
input by SHA-256. [Evidence notes](evidence/2026-12-30-aml-adapter/README.md) and
[checksums](evidence/2026-12-30-aml-adapter/SHA256SUMS) cover retained captures.

## Result and scope

The [restricted C adapter](../../../tools/aml-native/adapter.md) implements the
pinned engine callback surface with fixed private-image storage, bounded input
views, one deadline and a sticky failure fence. It performs no syscalls, physical
mapping, privileged IRQ operation or external work. Both freestanding target
links resolve all 52 required callback/hook imports strongly and have no remaining
external symbols. Sanitized host execution passes 65 cases and five mutation
controls, using the same adapter source.

This adds no Knytos kernel dependency, service, signed image or native clock
adapter. No Knytos guest boot executes in this qualification. Input/result
framing, isolated early launch, actual admitted input/image/stack ownership,
exact-domain retirement and the public-selection/custody split remain pending.
Production trust remains disabled. No existing security finding is closed.

The engine remains uACPI revision `7b85651fb9c0d3f7c8a6c060a1788ce62ed56eaa`,
archive SHA-256
`6668e4b98e151ef1684843f4a4c483bc5be293c7d156babe5079886a3c732743`,
with the existing reviewed policy/cleanup patch. The
[earlier compile-only checkpoint](2026-12-30-aml-freestanding.md) remains unchanged.

## Callback and storage contract

Each image permits one begin attempt and no reuse. Span descriptors are copied;
their immutable bytes remain borrowed through actual worker retirement. Mapping
returns only subranges of registered synthetic inputs, with exact pointer/length
view accounting. Sealing after table pinning closes all new maps and RSDP lookup
before namespace load/evaluation, including table-address aliases.

The allocator has a fixed 4 MiB aligned arena and sorted extent metadata for
4096 live allocations. It counts rounded extents, bounds cumulative allocations
at 100,000, validates pointer/kind before free and has no external allocation
fallback. Fragmentation may reject. The adapter's writable static sections total
4,323,568 bytes on each target, including fixed metadata. Future launch admission
must account for the complete final image, input, other metadata and stacks;
4 MiB alone is insufficient. None of these counters represents a kernel refund.

The first observed failure remains sticky. Further alloc/map attempts reject;
free/unmap retain existing private state. A subsequent engine success, cleanup
attempt or begin cannot reopen publication. Successful reset and `finish` require
sealed input, no fault, remaining time and zero allocations/views/logical IRQ
depth. That check covers private bookkeeping, not result validity, CPU quiescence
or root/borrow/stack retirement.

Semaphores reject when no unit is available for every timeout value. Spinlocks
and IRQ tokens implement logical serialization within one private engine thread;
they do not read or change CPU interrupt state. Hardware, asynchronous work,
firmware requests, waits/sleeps and dynamic-table/Notify opcodes deny. Denied
callbacks do not dereference hardware/output pointers or invoke handlers. Clock
rollback, read failure, reentry and deadline overflow reject; one captured
deadline and dispatch budget cover load/evaluation without restart. The native
frontend must clip this local budget to the original parent deadline.

## Target and host qualification

Tools were Apple Clang 21.0.0 (`clang-2100.5.3.3`), LLVM object tools 22.1.8 and
the pinned Rust LLD 23.1.5. Full versions and commands are in the manifest.
The core's reviewed header closure is extended only by the adapter interface.
The combined audit checks ELF64 target/byte order, strong function exports in
executable read-only sections, no writable executable or dynamic-runtime sections,
and only static compiler stack records. All materialized engine C/header hashes
match the baseline after the full qualification.

| Target | Resolved required imports | Remaining imports | Writable static bytes | Largest adapter frame |
| --- | ---: | ---: | ---: | ---: |
| AArch64 | 52 | 0 | 4,323,568 | 96 bytes |
| x86-64 | 52 | 0 | 4,323,568 | 120 bytes |

These are relocatable-object and per-function figures. Final ELF load segments,
stack/call-chain peak, guards, runtime callback timing and C/Rust layout bridges
remain unqualified. The four private adapter entry points are also checked as
strong functions; no Rust bridge exists yet.

| Artifact | SHA-256 |
| --- | --- |
| Arm adapter object | `25bd85504efa92f9f64b00fe815a929e19f62e6154b8e24f8c73808d6ddfa3ad` |
| Arm combined engine/adapter object | `44262c014ee7534a87be36d8d820401c4b6bcac3d84a6d02bf55c883fe593d74` |
| x86 adapter object | `1ede41439831e355301e697a490ee9bd9e05f14548efd0fe8e36b0d8745753bf` |
| x86 combined engine/adapter object | `7a5fb761f29089a3cc9cfca84c048f5d411fb7d5e2f6fb6549203106bc298bac` |
| Sanitized host test executable | `fb5e6b678a7780a9702acb7f8ae6fe879f14809c2cc325efc3b6108ba33dd9a2` |
| Synthetic compiled DSDT | `e4a3604d883c51d8597a2a5e6e124a1dee7c9ed60b464abb84994cf0b9bb36fb` |

The 47 direct cases cover exact arena capacity, alignment/fragment reuse and
churn, live/cumulative/heap limits, invalid free/kind, span overflow/overlap,
view lifetime/capacity, phase closure, deadline/clock faults, serialization,
hardware/async denial and terminal retention. Hardware tests use invalid pointers
and handler addresses to detect accidental dereference/invocation under ASan/UBSan.

The 18 real engine cases use read-only input pages and a monotonic host clock.
`MAIN` returns 42; the TPM `_CRS` method returns a buffer. Both reset/finish with
zero allocations, bytes and views. The `_CRS` test verifies type and disposal;
it is not native resource parsing or admission. Infinite-loop dispatch exhaustion,
method recursion, oversized allocation, MMIO/table aliases, ports, PCI, sleep,
stall, Notify, dynamic tables and an unavailable event reject. Rejected workers
retain accepted private state until process exit. The loop stops at exactly
20,000 dispatches, retaining 257 allocations/15,864 bytes and one input view.
Host process exit does not qualify Knytos physical release or isolation against
arbitrary C corruption.
ASan instruments the enclosing static arena, not each internal allocation's
bounds/lifetime. No per-extent poisoning or red zone is installed; successful
sanitized runs do not establish absence of intra-arena memory errors.

## Controls and retained preflights

Five separately compiled adapter mutations must abort on the harness's policy
assertion, with no ASan/UBSan fault:

| Mutation | Discriminating case |
| --- | --- |
| Permit registered mapping after seal | `map-closed` |
| Overwrite the first failure | `live-limit` followed by terminal checks |
| Free private allocations after failure | `failure-retention` |
| Ignore the captured deadline | `deadline` |
| Ignore the configured heap ceiling | `heap-limit` |

The first run failed at the engine-loop expected-failure assertion: the runner
supplied numeric ordinal 6, which denotes heap exhaustion, for dispatch exhaustion.
The correction uses names resolved to the C enum constants. The failed command,
manifest and assertion remain separate from passing repeats. Earlier source
versions/binaries were not independently retained; their hashes and captured
diagnostics remain available. No sanitizer fault was observed in that failure.

The intermediate 61-case, 62-case/five-control and 65-case/five-control manifests
remain separate. Initial host links warned that the test input's requested 64 KiB
alignment was reduced to the segment's 16 KiB maximum. The final harness requests
16 KiB and confirms page protection; no final alignment warning is present.
The final repeat adds the complete combined-object audit without changing the
adapter source or closing native qualification gates.

Next integration remains the bounded worker capsule/query/result frontend,
authenticated embedded image and private early launch, native clock and complete
ownership qualification, followed by cancellation/fault/stale-result tests and
the custody phase split. Captured q35 routing limits, hardware brokerage, Arm TPM
transports, SBSA and physical platforms remain outside this checkpoint.
