# M5 native trace metadata

Select `--native-trace-metadata` after `--native-io-queue`. Build the complete
actual trace, BIF-trace and breakpoint modules while qualifying their independent
metadata prefix. Preserve the full constructor boundaries: managed dispatcher
and opcode-dependent trap export initialization remain unsupported.

## Acceptance

- Strict-compile all three complete providers and the fixture. Link an unwrapped
  retained consumer without strong imports. Remove every provider copy in five
  omission controls. Verify nonnative preprocessing preserves pinned source.
- Require startup thread context, real initialized code storage, no registered
  progress participants and a one-attempt fence before constructor mutation.
- Construct the actual legacy session, system/session/tracer RW locks, cleaner
  and breakpoint mutexes, counters, profile/logger metadata and empty tracer
  hash. Check real default fields, empty lists, all hash callbacks, empty buckets
  and breakpoint index. Leave trap export and dispatcher unstarted.
- Execute real metadata getters, atom-only logger replacement, empty tracer
  lookup and actual legacy weak-tuple construction. Retain the tuple and all
  metadata through worker reads and exact join.
- Reject repeated/out-of-order/worker construction, missing prerequisites,
  unsupported full initialization, message dispatch, late hash clear and early
  reads. Reject each lock and both hash allocations; retain the complete partial
  graph and original backing through terminal abort without finalizers/replay.
- Give all nineteen fixtures their signed `time=call` grant. Run the focused
  group and all 395 fixtures plus three controls in a fresh SMP=2 rolling guest.
  Retain the preceding 192 MiB disk selection, 256-slot campaign policy, clock
  age and original deadlines. Inspect every stored payload, bitmap and signed
  image, and verify exact preceding receipt-owned root retirements.

Success emits INFO `erts.trace.metadata`. This extends console source separation;
independent capture and sinks remain open. See the
[contract](../reference/erts-trace-metadata.md) and
[qualification](../reports/milestones/2026-12-03-erts-trace-metadata.md).
