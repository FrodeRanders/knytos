# M5 filename policy and process-index construction

Select `--native-process-core` after `--native-vm-foundation`. Share the next
native `erl_init` calls with the qualification entry: actual common filename
policy, process locks, process-list allocation setup and nonlegacy process-table
construction. No live process, scheduler, atom table or managed participant is
created.

## Acceptance

- Compile complete touched modules under strict warnings, preserve nonnative
  branches, link an unwrapped retained consumer and reject seven provider
  omissions after removing every archive copy of the omitted member.
- Require fresh startup after the complete VM foundation. Reject replay, worker
  entry, missing prerequisites and invalid/nonlegacy profile parameters before
  construction. Fence each entered component and retain the complete accepted
  prefix, callback, pool, locks, pending source and original backing through
  terminal failure.
- Use UTF-8 by default for native filename policy, with an explicit Latin-1
  override. Preserve the upstream warning/printable-character choices; reject
  invalid or late mutation. Do not infer native policy from Unix locale state.
- Construct the real 1024 index locks and process-exit callback, 200-block
  process-list pool and empty table. Check upstream rounding from 1025 requested
  slots to 2048, plus the 1024-slot case, all null entries, free-ID permutation,
  invalid-element metadata, count and zero reduction counters.
- Have a native worker inspect the published table under its real read lock and
  exercise the first/last index locks. Require the actual process exit callback
  and exact join before releasing event/payload borrows. No process-ID issuance,
  insertion/removal, process locks on live processes or managed progress is
  qualified by empty-table inspection.
- Inject last-index mutex rejection after 1023 accepted locks, exit-handler
  rejection after all locks, process-list allocation rejection, table rwmutex
  rejection and table backing rejection. Observe exact retained phases/backing.
- Run thirteen new cases in a focused guest, then all 225 fixtures and three
  controls in one fresh SMP=2 guest. Retain the explicit 80 MiB disk, existing
  256-slot/CQ campaign policy, 5000 ms clock sample age, 180-second boot and
  60-second case deadlines. Verify all 252 payloads and the exact reachable
  bitmap.

Success emits INFO `erts.startup.process`. Scheduling, active processes,
process-table mutation, atom initialization, correction producers, full VM/BEAM
execution and the native orderly shutdown bridge remain open.

The [qualification](../reports/milestones/2026-12-01-erts-process-core.md) passes
225 unfiltered fixtures and three controls after a 24-fixture focused run. All
252 stored payloads and the exact bitmap verify on the existing campaign disk.
