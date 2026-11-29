# M5 common errno initialization and lookup

Extend the real early prefix through its next call, `erts_errno_init`, with
explicit `--native-errno` after `--native-global-alloc`. Build the whole common
`erl_errno_str.c` and preserve its nonnative behavior. Keep full I/O startup,
managed progress and the remaining early-init suffix separate.

## Acceptance

- Initialize the real permanent error-name cache after real global allocator
  publication. Native startup requires that prefix and fences each attempt.
  Do not install a replacement error table or silently use the upstream
  pre-allocator malloc fallback on an unprepared native lookup.
- After native thread late initialization, execute real
  `erts_errno_late_init`. Startup identity precedes mutable phase reads;
  repeat initialization rejects before lock mutation or replacement. Release
  publication only after complete read/write lock preparation. A worker must
  acquire that publication before inspecting common errno state; lookup before
  publication rejects through bounded terminal reporting.
- Exercise real cached names and aliases, zero, negative and full-width unknown
  values. Real uncommon-name hash construction and growth use real typed
  allocation and native registered read/write locking. Two native workers use
  shared unknown keys; retained strings keep their identity across growth and
  exact joins. A passing run does not independently prove every race schedule.
- Compute native signed formatting magnitudes in unsigned arithmetic, including
  `INT_MIN`, all supported variadic signed widths and both signed-word helpers.
  Preserve nonnative source. Compare actual common formatting to independent
  expected strings under UBSan; require the unpatched control to reject signed
  minimum negation. Retain the failed guest captures and exact mismatch.
- Reject worker lookup before lock publication, repeated lock initialization
  and injected lock-constructor submission failure. Retain the complete cache,
  tables, original backing and any existing lock through one report and domain
  abort, with no finalizer, replacement, replay or failing-stack cleanup.
- Keep permanent cache/hash strings and their lock for runtime lifetime.
  Drain and join workers before normal C exit disposes plain C backing. Zero
  remaining C blocks supplies no lock destruction, TSD retirement, physical
  release or graceful runtime shutdown proof.
- Retain an unwrapped consumer of actual early/late init and lookup. Require
  strict common GNU23 / `-Wall -Werror` and actual fixture C11 /
  `-Wextra -Werror`, nonnative source preservation, expected link omission
  failures and no unresolved strong import.
- Run the complete unfiltered signed campaign, including all earlier cases,
  with the same 128-slot policy, explicit 32 MiB disk, five-second clock sample
  age and original deadlines. Inspect all payloads, disjoint allocations and
  the exact reachable bitmap. No capability owner, persistent format or cleanup
  family is added.

## Qualification

The [2026-11-29 qualification](../reports/milestones/2026-11-29-erts-errno.md)
passes all 127 signed cases and three controls, including cases 198–201 and the
existing poll-handoff case after complete-record observation was corrected.
Seven link omissions and seven signed-format UBSan modes pass their expected
checks, with an unpatched-source rejection control. Four host tests verify
serial record boundaries. The normal errno domain releases 22 C blocks with
zero remaining blocks after exact worker drain. All 154 payloads, disjoint
allocations and the exact bitmap verify on the explicit 32 MiB disk, leaving
6301 free blocks. Original deadlines, five-second clock policy and the reviewed
128-slot campaign policy are unchanged. Two failed filtered runs and the first
failed full observation remain separately captured. Later I/O/startup, hash
concurrent first construction and runtime retirement remain separate gates.
