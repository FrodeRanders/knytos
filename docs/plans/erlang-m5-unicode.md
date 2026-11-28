# M5 common Unicode prerequisite

Build the pinned common Unicode module unchanged and execute its pure UTF-8
analyzer and caller-owned list constructor. `erts_atom_put_index` requires
`erts_analyze_utf8_x`; qualifying this dependency does not require a synthetic
atom table, process heap or allocator dispatch table.

Qualified on 2026-11-29: strict whole-module builds, byte identity, retained
consumers and archive omission pass. All 70 signed fixtures and three controls
pass using the reviewed 128-slot campaign profile. All 97 payloads and the
exact bitmap verify on the unchanged 16 MiB disk, leaving 430 free blocks.
The initial source-checkout failure remains separate in the
[qualification](../reports/milestones/2026-11-29-erts-unicode.md).

## Acceptance

- Require explicit `--native-unicode` after native early-state qualification.
  Build the real whole `erl_unicode.o` through generated upstream Make and
  repeat strict compilation. Preserve its pinned source byte-for-byte.
- Retain actual `erts_analyze_utf8`, `erts_analyze_utf8_x` and
  `erts_make_list_from_utf8_buf` consumers. Omitting the Unicode archive must
  reject all three. Accept no unresolved strong imports or replacement common
  providers; discard unused module sections through ordinary linker GC.
- Execute both analyzers over all 1112064 Unicode scalars and all 2048 forbidden
  surrogate encodings on startup and a real ERTS worker. Accept noncharacters
  as scalars, independently of host locale.
- Check every non-ASCII lone leading byte, selected overlong/invalid continuation
  and out-of-range encodings, each proper prefix of two/three/four-byte samples,
  empty input, exact consumed/error positions and Latin-1 counts.
- Check mixed-width character limits, the 255-character atom boundary, and
  resumable one-character budgets using the returned byte position without
  replaying an accepted prefix. Verify character-limit precedence over budget
  exhaustion.
- Construct only nonempty validated suffixes into sufficient caller-owned term
  words. Check codepoints, byte/character counts, heap-pointer advancement,
  preserved tail and surrounding sentinels; retain every word through its last
  observation. Do not invoke a process-allocating constructor.
- Retain the worker argument through exact join and require no C heap growth
  during the helpers and zero blocks after fixture thread-event cleanup.
- Run the complete signed campaign with the existing 16 MiB store and original
  deadlines. Use the reviewed 128-slot deployment campaign profile; preserve
  default resource policy. Verify all final payloads and the exact bitmap.

This closes the selected UTF-8 dependency only. Unicode BIFs, normalization,
filename conversion, atom-table initialization, allocator constructors/full
startup, progress registration/reclamation and complete emulator boot remain
open. No capability owner, cleanup family or runtime ABI is added.
