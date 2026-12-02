# M5 native empty catch and code-range storage

Select `--native-code-storage` after `--native-term-core`. Qualify the actual
`init_load` constructor and its real catch/range providers as interpreter and
loader prerequisites. This step initializes storage; it does not initialize the
interpreter or load code.

## Acceptance

- Strict-compile complete `beam_load.c`, `beam_catches.c`, `beam_ranges.c` and
  the fixture. Link an unwrapped retained consumer without strong imports and
  reject six actual provider omissions after removing every archive copy.
  Preserve nonnative source preprocessing.
- Share actual `init_load` with the future native `erl_init` call site. Require
  startup identity, completed BIF metadata and no progress participants. Fence
  repeats before mutation; retain every accepted constructor prefix on failure.
- Construct three catch pools sharing the original 1024-slot vector, three
  empty code-range sets and the actual eight-pointer crash-dump literal scratch
  allocation. Zero range-entry bytes does not mean zero backing.
- Use actual empty function-info/address lookups from startup and a worker.
  Return before null-array arithmetic for the empty native range. Reject empty
  active/staging catch slots before reading uninitialized vector elements.
  Join the worker exactly before ordinary C backing disposal.
- Exercise repeat, worker, prerequisite and direct child-constructor ordering
  rejection; reject each actual allocation, including literal scratch after the
  catch vector is accepted. Keep the timer and busy worker/TSE owner on abort.
- Reject all eight unqualified catch/range staging, population, deletion and
  purge entry points before mutation, even when their arguments are invalid.
  No fake Process, instruction labels or successful loader stub is supplied.
- Include the new fixtures in the existing signed `time=call` selection. Preserve
  the first no-grant harness failure separately and repeat with original deadlines.
- Run eighteen new cases, then all 349 fixtures and three controls in a fresh
  SMP=2 rolling guest. Preselect a 160 MiB disk for the increment: the preceding
  144 MiB campaign left 32242 free 512-byte blocks. Keep policy, clock age and
  original deadlines. Verify signed images, all persisted payloads, exact bitmap
  and confirmed receipt-owned retirement between generations.

Success emits INFO `erts.code.storage` through the common console. Independent
capture/sinks, code staging/loading/purging, interpreter/BEAM execution, managed
scheduling and orderly OTP shutdown remain open. See the
[contract](../reference/erts-code-storage.md) and
[qualification](../reports/milestones/2026-12-02-erts-code-storage.md).
