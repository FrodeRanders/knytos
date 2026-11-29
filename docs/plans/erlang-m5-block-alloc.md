# M5 common local block allocation

Execute OTP's actual thread-safe adaptive-fit allocation, resize and free APIs
on the native system allocator. Keep global allocator dispatch/startup, fixed
allocators, tags, pools, managed progress and initialized NIF/time state as
separate integration gates.

Qualified on 2026-11-29: strict builds, the unwrapped retained consumer and
four provider-omission controls pass. All 102 signed fixtures and three controls
pass. All 129 payloads and the exact bitmap verify on the explicit 32 MiB disk,
leaving 20246 free blocks. See the
[qualification](../reports/milestones/2026-11-29-erts-block-alloc.md).

## Acceptance

- Require explicit `--native-block-alloc` after native poll wake. Build whole
  common `erl_nif.c`, `erl_time_sup.c` and `time.c` through generated upstream
  Make, together with the native OS assertion object. Preserve nonnative common
  source; retain strict compilation, source hashes and real link dependencies.
- Make the native vector header include its own `size_t` definition. Link a
  retained consumer including `erl_nif.h` before `sys.h` and referencing actual
  block allocation/resize/free and assertion functions. Reject each of the four
  new provider omissions and all unresolved strong imports.
- Route native OS assertions through the existing bounded assertion report and
  domain abort. Route the two common monotonic-regression branches through a
  bounded native report retaining full signed 64-bit previous/current values;
  preserve nonnative error paths. Neither terminal route invokes emulator
  shutdown, failing-stack cleanup or C finalizers.
- Exercise fresh local thread-safe adaptive-fit instances with the actual
  nonfixed standard type, tags disabled, no pool and default system callbacks.
  Do not synthesize an `erts_allctrs` table or initialize common time with fake
  getters. NIF and common-time entry guards must reject unexpected runtime use;
  an unwrapped retained consumer proves the real provider closure separately.
- Check alignment, zero/NULL semantics, overflow rejection, fragmentation and
  reuse, extra multiblock carriers, single-block carrier growth/shrink and
  transitions between both classes. Verify data and live-block counts.
- Inject system allocation and resize rejection. Check the failed resize's
  original pointer, contents, live count and backing remain usable until the
  caller explicitly frees it. Injection is not a kernel mapping-failure test.
- Retain the allocator and block through a real native worker's resize and
  exact join. Free only after that borrow ends, then execute actual local stop;
  normal C exit must release only the utility mutex and leave zero C blocks.
- Reject actual live MBC and SBC stop before owner mutation/release. Exercise
  OS assertions on startup and a worker, and full-width monotonic diagnostic
  helpers including failed output. Retain snapshots, block contents and complete
  carrier/mutex owners through one report attempt and domain abort. Observe
  exact-domain kernel abort for the worker case. Helper tests do not inject an
  actual clock reversal into an initialized time supervisor.
- Run the full signed campaign with the reviewed 128-slot policy, explicit
  32 MiB disk and existing deadlines. Inspect all persisted payloads, disjoint
  allocations and the exact bitmap. Keep failures separate from passing repeats.

No capability owner, runtime ABI, persistent format or cleanup family changes.
The qualified release is local C backing, not physical retirement or arbitrary
ERTS enclosing lock/IRQ contexts.

With the local-block-only archive set, the retained [global allocator consumer](evidence/erts-block-alloc/allocator-frontier.c)
still rejects twelve unresolved dependencies: timer-type sizing, best-fit and
good-fit constructors, scheduler-specific preallocation and whole-emulator
shutdown/MSACC/code-index providers. The [diagnostic](evidence/erts-block-alloc/allocator-frontier.txt)
and [command](evidence/erts-block-alloc/allocator-frontier-command.json) preserve
that compile/link frontier; the initializer was not executed. Those providers
must be implemented or linked from their actual owners before global startup.
