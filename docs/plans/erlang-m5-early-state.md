# M5 common early runtime state

Build and execute actual `erts_term_init`, `erts_thr_progress_pre_init` and
`erts_pre_init_process` from the pinned common modules. These prepare term
representation checks and the runtime-lifetime progress/scheduler TSD keys
before allocation and scheduler startup.

Qualified on 2026-11-28: all three strict common builds, source preservation,
retained consumers and five omission controls pass. The complete repeat passes
69 signed fixtures and three controls with the explicit reviewed 128-slot
deployment campaign profile; the default remains 64. The first default-profile
run passed all eight new cases but reached the fixed registry's capacity after
64 desired deployments and is retained separately. All 96 final payloads and
the exact bitmap verify on the unchanged 16 MiB disk. See the
[qualification and artifact identities](../reports/milestones/2026-11-28-erts-early-state.md).

## Acceptance

- Require explicit `--native-early-state` after native allocator fatal handling.
  Build all three real common objects through generated upstream Make, repeat
  strict compilation, and retain real initializer/getter consumers without
  replacement common symbols or unresolved strong imports.
- Keep `erl_term.c` byte-identical and preserve nonnative progress/process
  source through native-macro removal. Omission controls must reject each
  common module, the common thread-fatal handler and the native TSD backend.
- Reject worker calls before reading mutable startup state. Permit one startup
  commit for each mutable initializer. Prepare its sole fallible TSD
  registration in a local value before changing common state; all following
  writes are infallible and finish with the initializer's commit flag.
- Execute term initialization, real common thread early initialization, progress
  pre-init and process pre-init in caller order. Observe distinct committed keys,
  default NULL progress/scheduler data and the unchanged initial progress value.
- Obtain current/later values from the actual API and check its comparisons on
  startup and a real ERTS worker. Do not manufacture progress, register fake
  managed participants or use a future value as reclamation authority.
- Retain the main stack argument through exact join and clear fixture thread
  events. Require zero remaining C heap blocks while preserving the common
  runtime-lifetime TSD registrations through normal exit.
- Exercise repeated and worker calls for both mutable initializers, failure of
  each TSD preparation and failed diagnostics. Require exact preparation counts,
  unchanged prior registrations/state, one bounded report and terminal domain
  abort without finalizers, replay or cleanup on the failing stack.
- Run the complete signed campaign with the existing disk/deadlines and no case
  filtering; verify final object payload hashes and the exact persisted bitmap.
- Keep the failed 64-slot default-profile run separate. Use the reviewed
  128-slot deployment campaign profile for the 69 simultaneously desired
  fixtures, preserving all other defaults and the fixed owner/admission policy.

This prepares early state only. Full `erts_thr_progress_init`, managed/unmanaged
registration, grace periods, deferred reclamation, scheduler/process creation,
allocator startup, global literals, refresh ownership and complete emulator boot
remain separate work. Zero C heap blocks does not mean the TSD registrations
were retired or physical resources were released. No capability owner or
runtime ABI is added.
