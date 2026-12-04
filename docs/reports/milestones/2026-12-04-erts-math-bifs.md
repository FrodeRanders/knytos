# M5 native math BIF qualification — 2026-12-04

The complete actual `erl_math.c` now supplies all 24 native math entry points
on a real unpublished Process. Stored binary64 vectors independently computed
with Python/host math cover every entry point within eight ULPs. Exact cases
cover small/bignum conversion, unrepresentable bignums, domain/overflow/type
errors, signed zero, subnormals and zero underflow. The selected vectors are
functional checks, not a universal accuracy bound.

Native `acos/1` and `asin/1` preserve finite results when errno is ERANGE while
retaining EDOM fallback rejection. Nonfinite values still reject through the
existing native value-based FP policy. A complete pinned original provider,
with one BIF rename, calls real SDK asin before forcing ERANGE; its original
condition rejects after allocating a finite float. The corrected provider
accepts that condition. A real acos call followed by forced EDOM exercises the
late ordinary error while retaining its fragment through further work. These
controlled errno observations do not attribute natural errno behavior to one
particular SDK backend. Nonnative preprocessing is unchanged.

Six cases cover normal execution, first/late float-allocation rejection,
worker allocation/terminal retention and the original errno control. Input terms,
actual plain Process fragments, main lock and complete worker/TSE/join/timer
owners survive terminal failure without replay. Fresh workers execute actual
math with their own errno and FP state while startup retains different control/
status and errno values through exact join. Normal joins precede actual plain-
fragment/lock cleanup. Generic off-heap/NIF, managed and physical cleanup remain
unqualified.

The SDK offers strong C and weak Rust compiler-builtin math definitions. Removing
only the C acos provider can still link through the weak provider. Final omission
controls remove both, and link records preserve the actual selected implementation.
The port does not force an archive-order change for the rest of the runtime.

The complete corrected and original providers, normal fixture and original
control compile with strict warnings. A retained 24-entry math/Process consumer
links with no strong imports; only optional weak getentropy remains. Six omission
controls remove every copy of the ERTS math, big-integer conversion, heap-fragment,
Process or allocator provider, or every SDK acos provider from both archives,
and require the expected unresolved symbol. Exact
[reconstruction](../../plans/evidence/erts-math-bifs/source-rebuild-result.json)
reapplies the declared patch to reproduce the complete math source and Make
template. The native errno policy preserves nonnative preprocessing.

The first focused preparation failed before guest boot: an extra map option
overrode the C builder's required map path, preventing manifest creation. The
runner now uses the builder-owned maps. The
[separate failed capture](../../plans/evidence/erts-math-bifs/failed-preparation-result.json)
retains the original logs, exact runner delta and artifact identities; its
unsigned executable is byte-identical to the passing repeat. No runtime source
changed for that correction. SDK
[fallback evidence](../../plans/evidence/erts-math-bifs/sdk-fallback-result.json)
separately demonstrates why removing only the C provider is insufficient.

The corrected focused SMP=2 rolling guest passes 17 fixtures
and three controls. The fresh full rolling guest passes all 476
fixtures and three controls, including six new cases. Its
475 preceding exact-root retirement observations
cover successive generations on reused ASID 18 and principal
`0x854daa00ca05d5a7`, without forced retirement or lifecycle acknowledgement.
These qualify fixture-domain retirement only. The normal math fixture exits with
1239 released blocks, 0 remaining blocks,
2508902 bytes of requested heap peak and 2064 bytes of
sampled stack use. Both the normal and original control complete exact worker
joins before actual plain-fragment/lock cleanup.

Read-only inspection after QEMU stops verifies all 500
persisted payloads, disjoint allocations and the exact reachable bitmap,
leaving 46933 free 512-byte blocks. All
496 staged executable payloads match their signed image
hashes; 4 objects contain runtime store state. The
campaign retains its preselected 256 MiB disk; the preceding campaign left
55480 free blocks. The 256-slot/CQ policy, signed time grants, 5000 ms clock sample
age, 180-second boot and original 60-second transition-plus-fixture deadlines
remain unchanged. Production defaults and storage formats are unchanged.

Four serial-observation and seven rolling-deployment host tests pass. The
manifest verifies 283 repository input hashes and records
114 evidence-file hashes; the frozen export contains
190 input identities. Stored
[oracles](../../plans/evidence/erts-math-bifs/math-bifs-oracle-vectors.json),
SDK definitions and per-fixture link selections preserve the numeric and backend
scope without assuming one math implementation for the whole runtime.

The retained full-registry `init_emulator` dependency probe still fails linkage,
now with 163 unresolved symbols against
187 without the new archive. All 24 math BIF
names resolve and no new names are added. This closes their component dependency
set without qualifying managed arithmetic, remaining registry handlers or
interpreter readiness. The
[probe](../../plans/evidence/erts-math-bifs/interpreter-probe-result.json)
retains both commands, symbol sets and expected failure diagnostics.

The [contract](../../reference/erts-math-bifs.md),
[manifest](../../plans/evidence/erts-math-bifs/summary.json) and
[reproduction commands](../../plans/evidence/erts-math-bifs/reproduction.json)
retain scope, identities and diagnostics. INFO `erts.math.bifs` and
`erts.math.control` preserve common-console framing. Independent sinks, other BIF
families, managed execution, official interpreter/BEAM boot and orderly OTP
shutdown remain open.
