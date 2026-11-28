# M5 common utilities and caller-owned terms

Build the real common `utils.o` and `big.o` through generated upstream Make,
then execute the common print dispatcher and primitive term builders on native
startup and an actual ERTS worker. This closes a dependency of common allocator
reporting without fabricating atom tables, global literals or thread progress.

Qualified on 2026-11-28: strict compilation, source preservation, both internal
library variants and all six omission links pass. The complete signed campaign
passes 53 fixtures and three controls. Both new domains finish with zero C
allocations after exact join. All 80 object payloads and the exact reachable
bitmap verify on the unchanged 16 MiB disk. See the
[qualification and artifact identities](../reports/milestones/2026-11-28-erts-common-utils.md).

## Acceptance

- Require explicit `--native-utils` after `--native-alcu-init`. Link actual
  common objects with both real internal-library variants and the native SDK.
  Omission controls must reject missing common utilities, big-integer helpers
  and internal formatters. Accept no unresolved strong imports.
- Compile both complete source files with strict metadata-preflight flags.
  Preserve pinned nonnative source, including literal whitespace; keep `big.c`
  byte-identical. Supply native `erts_isfinite` through actual C classification.
- Give native `SysIOVec` an opaque `void *` byte-span base. Independently check
  its field types, size, alignment and offsets against the existing LP64 record.
  This record supplies neither descriptors nor an I/O provider.
- Route common `erts_print` through the qualified console/buffer/callback
  formatter. Reject descriptor selection before formatting with `-ENOTSUP` and
  `errno=ENOTSUP`. Keep direct descriptor formatter linkage unsupported.
- Check fixed/bounded/dynamic buffers, callback success and partial-consumption
  failure, growth failure, stdout/stderr and fixed FILE dispatch. Preserve
  upstream failure semantics and never replay a callback.
- Check unsigned/signed small and big integers, cons, strings and lists with
  sizing queries, guarded real C heap backing, actual tags/digits/content and
  exact heap advancement. Retain the backing through every term observation;
  free only after the last borrow. No term escapes its owning scope.
- Keep libc tuning explicitly unsupported, with unchanged unknown option
  statistics. Initialize those statistics before worker publication.
- Exercise finite limits, subnormal, signed zero, infinities and NaN; retain
  startup's stack argument through exact worker join. Require C allocation
  counts to return to their entry baseline and zero after thread-event cleanup.
- Run the complete signed campaign without filtering, extra disk space or
  extended deadlines. Retain significant failed preflights separately.

Full allocator startup/carrier operations, atom/global-literal publication,
process heaps/GC, thread progress, emulator shutdown and complete ERTS startup
remain open. Caller-owned plain bytes use the existing Rust-owned C allocation
list and introduce no capability owner or physical-retirement qualification.
