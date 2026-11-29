# M5 native terminal exit

Close the global allocator's legacy shutdown link dependencies through a real
native terminal policy. Execute common exit requests while complete local
allocator/block/mutex owners remain held. Coordinated Erlang halt and global
allocator execution remain separate work.

Qualified on 2026-11-29: strict builds, the retained global-init/exit consumer
and three omission controls pass. All 118 signed fixtures and three controls
pass. All 145 payloads and the exact bitmap verify on the explicit 32 MiB disk,
leaving 13218 free blocks. See the
[qualification](../reports/milestones/2026-11-29-erts-terminal-exit.md).

## Acceptance

- Require explicit `--native-terminal-exit` after allocator prerequisites.
  Preserve nonnative `erl_init.c`, repeat strict whole-object compilation and
  check the actual fixture under C11/`-Wextra`/`-Werror`.
- Retain an unwrapped consumer referencing actual `erts_alloc_init`,
  `erts_exit`, `erts_flush_exit` and `erts_exit_epilogue`. Reject omitted common
  initialization, allocator and native diagnostic providers. Allow no unresolved
  strong import, dummy legacy provider or replacement dispatch table. Verify
  all six former shutdown dependency names are absent from the consumer ELF.
- Native exit requests always attempt one bounded report then abort the whole
  domain, including zero status, flush requests and an initialized phase marker.
  Preserve the requested code/flush/phase values. This supplies no successful
  flush, crash dump, graceful status-zero halt or C finalization contract.
- Use private stack formatting only: no allocation, stdio, common term
  formatting, mutable shared formatter state or cleanup. Bound the format scan,
  every string argument and complete write. Support `%s`, `%d`, `%u`, `%%`;
  unsupported/incomplete conversions stop with an explicit marker before
  reading an argument of unknown type. Failed output must still abort.
- Execute full-width signed/unsigned scalar reporting, escaped percent,
  sanitized strings, bounded long format, unsupported conversion without an
  argument, NULL format and failed output. An orphan epilogue rejects through
  the existing bounded fatal boundary.
- Keep a real allocated payload, main carrier and held native instance mutex
  unchanged through reporting and abort. Verify exact data/instance snapshots,
  backing counts, no carrier free and no C finalizer. The worker case retains
  its complete argument/allocator borrow through main's exact join and observes
  kernel abort of that exact address space. The initialized marker is injected
  metadata, not an initialized scheduler/NIF/runtime experiment.
- Run the complete signed campaign with the existing reviewed 128-slot policy,
  explicit 32 MiB disk, no filter and unchanged deadlines. Verify every persisted
  payload, allocation disjointness and the exact reachable bitmap.

The report is bounded per request in these caller contexts. Concurrent exit
arbitration, reentrant console/IRQ contexts and coordinated runtime shutdown
remain unqualified. There is no new capability owner, runtime ABI, persistent
format or cleanup family. Domain abort retains complete owners until the
kernel's existing termination path; this is not a physical-retirement proof.
