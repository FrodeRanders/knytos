# M5 terminal allocator failures

Route the real common allocator fatal helpers through bounded native diagnostics
and domain abort. This removes the incomplete emulator shutdown dependency from
that path while preserving allocator owners until termination. It does not
execute full allocator initialization or qualify carrier operations.

Qualified on 2026-11-28: strict compilation, nonnative source preservation,
retained helper linkage, all three omission controls and the separate legacy
shutdown-dependency control pass. The complete signed campaign passes 61
fixtures and three controls, including all eight terminal allocator domains.
Final inspection verifies 88 payloads and the exact bitmap on the unchanged
16 MiB store. See the
[qualification and artifact identities](../reports/milestones/2026-11-28-erts-allocator-fatal.md).

## Acceptance

- Require explicit `--native-alloc-fatal` after the common utility mode. Build
  actual `erl_alloc.o` through upstream generated Make, retain all five common
  fatal entry points, and pass strict compilation and ELF/import checks.
- Preserve pinned nonnative source through native-macro removal. Without this
  mode, keep the existing exact source check. Retain the preceding unmodified
  allocator's failed shutdown-dependent link separately from the passing link.
- Reject omission of the common allocator, native diagnostic and system
  allocation provider. Do not replace common symbols with fixture stubs.
- Produce one bounded newline-terminated record containing numeric error,
  operation, type and full-width size. Do not read allocator metadata, format
  through stdio, allocate, run crash-dump/NIF cleanup, wait for thread progress
  or release an original resize allocation on this path.
- Read a size vararg only for the existing NOMEM contract. Exercise unsupported,
  absent and invalid type/error values without a vararg or table lookup.
- Exercise all five actual common helpers, real maximum-size allocation/resize
  rejection and intact original contents. Retain plain byte owners through abort;
  do not report them as cleaned up before domain termination.
- Exercise an actual worker holding a mutex while startup holds stderr and the
  exact join owner. Require whole-domain abort rather than ordinary worker exit,
  unlocked cleanup or finalizer execution. Failed diagnostic output still aborts
  once without replay.
- Run the complete signed regression campaign on the unchanged disk/deadlines,
  without case filtering. Verify final object hashes and exact allocation bitmap.

The console transport retains its existing ordinary-userspace, nonreentrant
contract. IRQ/signal contexts, simultaneous terminal callers, arbitrary outer
locks, full allocator startup, root physical retirement and normal emulator
shutdown remain separate qualification work. No capability owner or runtime ABI
is added.
