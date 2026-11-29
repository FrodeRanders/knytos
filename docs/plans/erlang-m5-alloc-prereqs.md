# M5 common allocator prerequisites

Advance the global allocator's retained dependency boundary using the actual
best-fit, good-fit, high-level timer and scheduler-specific preallocator modules.
Execute local strategy operations and pure timer sizing before global dispatch
or scheduler initialization.

Qualified on 2026-11-29: strict builds, the retained unwrapped consumer and
four omission controls pass. All 111 signed fixtures and three controls pass.
All 138 payloads and the exact bitmap verify on the explicit 32 MiB disk,
leaving 15990 free blocks. See the
[qualification](../reports/milestones/2026-11-29-erts-alloc-prereqs.md).

## Acceptance

- Require explicit `--native-alloc-prereqs` after local block allocation. Build
  the four whole common objects through generated upstream Make, preserve
  nonnative source, check the actual fixture under C11/`-Wextra`/`-Werror`, and
  retain an unwrapped consumer with four provider-omission controls. Allow no
  unresolved strong import or replacement common provider.
- Execute ordinary best-fit, address-ordered best-fit and good-fit with fresh,
  stable caller-owned instance/name storage, default system callbacks, no tags,
  fixed allocator, thread-specific state or pool. Check fragmentation/reuse,
  extra multiblock carriers, single-block resizing, both carrier transitions,
  overflow/zero/NULL behavior, data preservation and injected preparation/resize
  rejection. Injection is not an actual kernel mapping-failure experiment.
- Borrow all strategy instances and payloads through worker resize and exact
  join. Free payloads after join, end every metadata borrow, and execute actual
  local stop. Normal C exit releases only the runtime-lifetime utility mutex
  and leaves no C heap blocks.
- Extend local stop to best-fit and good-fit only with the prior ownership,
  unused-block, default-backing and external-quiescence requirements. Good-fit
  may execute only its exact private creation/destruction bookkeeping callback.
  Verify its identity before any mutation or mutex destruction. The callback
  only updates private pointers after list changes; it neither allocates nor
  blocks. Busy mutex, live payload and custom callback rejection preserve the
  complete prefix through bounded terminal reporting/domain abort.
- Route premature strategy atom formatting and invalid timer sizing through
  bounded native fatal diagnostics. Exercise both strategy paths, including a
  worker, and failed diagnostic output. Preserve instance snapshots, block data,
  carriers and mutexes, with one report attempt, no finalizers or failing-stack
  release. Observe exact-domain kernel abort for the worker failure.
- Execute the three real timer-type size queries on startup and a worker,
  checking stable nonzero sizes and no new owner. This does not initialize or
  schedule a timer. Link the actual scheduler preallocator constructor without
  executing it or synthesizing the missing global allocation table/progress
  state. Retain the next global-init consumer and its unresolved dependencies.
- Run the complete signed campaign with the existing reviewed 128-slot policy,
  explicit 32 MiB disk, no case filter and unchanged deadlines. Inspect every
  persisted payload, allocation disjointness and the exact reachable bitmap.

These guards diagnose state; external synchronization must end every block and
metadata borrow before destruction. Private free-list/tree/bucket roots may contain stale
pointers after stop; do not dereference them or reuse the instance. Only checked
closed-state fields, including the cleared good-fit auxiliary range, may be
observed. No capability owner,
runtime ABI, persistent format or cleanup family is introduced. Local backing
release adds no physical-retirement or arbitrary enclosing ERTS lock/IRQ proof.

With the allocator-prerequisite-only archive set, the retained [global-init consumer](evidence/erts-alloc-prereqs/allocator-frontier.c)
now rejects six legacy shutdown dependencies: `sys_tty_reset`,
`erts_exit_flush_async`, `erl_crash_dump_v`, `erts_msacc_enabled`,
`erts_msacc_key` and `erts_code_ix_finalize_wait`. The
[command](evidence/erts-alloc-prereqs/allocator-frontier-command.json) and
[diagnostic](evidence/erts-alloc-prereqs/allocator-frontier.txt) retain that
boundary. It requires a real native exit/shutdown contract; no dummy providers
are added, and global initialization is not executed by this step.
