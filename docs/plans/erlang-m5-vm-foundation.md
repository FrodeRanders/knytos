# M5 pre-scheduler VM foundation

Select `--native-vm-foundation` after `--native-time-core`. Share the native
`erl_init` prefix with the qualification entry: actual global literal setup,
monitor/link layout initialization, reference/unique counters, process-signal
constant validation and the common time constructor. This creates no process,
managed participant or scheduler, and does not boot the official VM.

## Acceptance

- Compile complete touched modules with strict warnings and preserve nonnative
  branches. Link an unwrapped retained consumer and reject seven provider
  omissions after removing every archive copy of the omitted member.
- Require fresh startup after integrated early initialization and before time
  construction. Fence each component before mutation; retain every accepted
  literal chunk, table, lock, pending timer and original backing through terminal
  failure. Reject repeat, worker, missing-prerequisite and time-first ordering.
- Replace only the native reference seed's gettimeofday input with the actual
  published UTC clock. Preserve upstream arithmetic. This is a uniqueness seed,
  not random entropy or a cross-node/restart identity guarantee.
- Verify the real tagged empty tuple and literal growth into a second owned
  chunk. Build only plain caller-written terms; transfer no off-heap resource.
- Run two real native workers generating 256 ordinary reference arrays and
  both forms of raw unique counter values. Require pairwise uniqueness and
  per-worker monotonic ordering, then exact joins. This is not process/BIF
  execution, scheduler registration or active magic-reference lookup.
- Inject unstarted literal mutex/chunk allocation, reference owner, second hash
  and second rwmutex rejection, observing exact retained phases/backing.
- Run ten new cases in a focused guest, then all 212 fixtures and three controls
  in one fresh guest. Preselect an 80 MiB disk for the enlarged 239-payload
  campaign: the preceding 64 MiB image had only 9699 free 512-byte blocks, and
  ten more images would consume most of that margin. Keep the existing 256-slot
  policy, CQ limits, 5000 ms sample age, 180-second boot and 60-second case
  deadlines. Verify every persisted payload and the exact reachable bitmap.

Success emits INFO `erts.startup.foundation`. The opt build's monitor/link and
signal constructors perform upstream layout/constant validation; they do not
implement monitor operations or signal delivery. Managed scheduling, process
and atom tables, periodic correction/refresh, full VM/BEAM boot and the native
orderly shutdown bridge remain open. No Unix signal API is introduced.

The [qualification](../reports/milestones/2026-12-01-erts-vm-foundation.md) passes
all 212 fixtures and three controls, with all 239 payloads and the exact bitmap
verified. The failed shared-event cohort and corrected focused run remain
separate in the evidence record.
