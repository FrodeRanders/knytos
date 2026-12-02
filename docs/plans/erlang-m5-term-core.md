# M5 native term hashes and static maps

Select `--native-term-core` after `--native-bif-core`. Build the complete actual
term-hashing, map, arithmetic, I/O and node-table modules as the next interpreter
prerequisites. Retain the real providers without substituting a Process or
inventing opcode labels. This step does not initialize the interpreter.

## Acceptance

- Strict-compile all five modules and the fixture. Link an unwrapped retained
  consumer without strong imports; ten provider omissions must reject after
  removing every archive copy. Preserve four modules byte-for-byte; verify the
  term-hashing module differs only by its declared shared IOV tail correction.
- Compare 41 actual portable hashes with an independent OTP 29 oracle, recording
  its exact ERTS version separately from target OTP 29.1.2. Cover numbers, atoms,
  nested tuples/lists, binaries, unaligned bitstrings, flatmaps and HAMTs. Check
  internal/salted hashes within the native VM only.
- Exercise actual static-factory map construction at sizes 0, 2, 31, 32, 33, 64
  and 256, reversed worker insertion and duplicate rejection. Keep consumed
  factory regions; never rewind a rejected constructor.
- Retain three normal binary references and all borrowed views through exact
  worker join, then explicitly release those references once. General factory
  cleanup, node/port operations and managed execution remain outside scope.
- Reject portable stack allocation/reallocation, internal stack allocation,
  unaligned hash scratch, first/second map scratch, static-factory capacity and
  worker map scratch. Retain accepted buffers, factory cursors, original backing
  and the busy worker owner through terminal abort without finalizers or replay.
- Compare incremental flat and IOV hashes at every split for eleven lengths and
  seven soft work budgets. Preserve partial hash state until completion. Use the
  complete original provider as a native counterexample control and reproduce
  the exact original/corrected function bodies on the host.
- Preserve the first failed internal-stack test separately: its original term
  did not spill this traversal's stack. Add a dedicated term shape and repeat in
  a fresh export without extending the original deadline.
- Run eleven new cases, then all 331 fixtures and three controls in a fresh
  SMP=2 rolling guest. Preselect a 144 MiB disk: the previous 128 MiB campaign
  left only 16664 free 512-byte blocks. Keep policy, clock age and deadlines.
  Verify signed images, all persisted payloads, exact bitmap and confirmed
  receipt-owned retirement between generations.

Success emits INFO `erts.terms`; the original-provider counterexample emits
`erts.terms.control`. Independent log capture and file/network sinks remain open.
See the [contract](../reference/erts-term-core.md) and
[qualification](../reports/milestones/2026-12-02-erts-term-core.md).
