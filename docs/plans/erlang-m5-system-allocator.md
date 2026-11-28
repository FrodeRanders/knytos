# M5 native system allocator

Implement the ERTS ordinary/aligned system allocator on the existing Rust-owned
C heap. Build the real common allocator and utility objects with genuine native
aligned-carrier support. Full allocator initialization and emulator boot remain
separate work.

Qualified on 2026-11-28: all seven native entry points link; strict compilation
passes for the native object and both common objects. The complete 43-case
signed campaign and three controls pass in one guest. Retained C exit reports
exactly two releases, and all 70 final stored payload hashes verify. See the
[qualification, preserved compile failures and artifact identities](../reports/milestones/2026-11-28-erts-system-allocator.md).

## Acceptance

- Require explicit `--native-sys-alloc` after native sleep. Propagate the backend
  marker through configure and generated Make, selecting only the implemented
  native source. Reject missing backend/profile and unsupported mseg selection.
- Build the native platform object and actual common `erl_alloc.c` and
  `erl_alloc_util.c` through upstream Make. Link all seven native entry points
  against their real declarations and the actual SDK, with no unresolved strong
  imports. Omission of the platform archive must reject.
- Enable the real aligned-carrier layout through an implemented aligned
  allocator; do not invent a mask to bypass the common allocator's layout checks.
  Scope the native mseg-only unused-input adjustment and verify nonnative source
  preservation. Keep common `erl_alloc.c` byte-identical to the pin without the
  later optional [fatal allocator mode](erlang-m5-allocator-fatal.md); that mode
  qualifies its native-only branch with nonnative source preservation.
- Delegate ordinary allocation/reallocation/release to the one C heap. Preserve
  original allocation ownership on nonzero resize failure and delegate zero/null
  behavior to the existing C ABI.
- Validate alignment and checked size rounding before aligned allocation. Prepare
  an aligned replacement, copy only the smaller logical byte range and release
  the original only after preparation succeeds. Actual release uses the C heap's
  retained original layout, never reconstructed caller-supplied metadata.
- Exercise ordinary/aligned success, failed preparation/resize, overflow,
  zero/null cases, grow/shrink content preservation, natural and actual native
  carrier alignment, balanced release and exact worker join.
- Retain ordinary/aligned bytes through normal C exit in a separate fixture and
  require exact final release counts. No new capability owner or cleanup family.
- Run the complete signed cohort without fixture filtering or larger deadlines,
  retaining significant failed preflights separately from passing builds.

The system layer owns plain C bytes through the existing runtime allocation
list. It adds no mmap, mseg, allocator cache, memory capability, principal or
physical-retirement authority. Full ERTS allocator initialization, carrier
migration, pressure, enclosing locks/IRQ contexts and whole-emulator allocation
behavior remain unqualified until separately executed.
