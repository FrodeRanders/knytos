# M5 common allocator utility bootstrap

Execute the real common `erts_alcu_init` and route the common
`erts_thr_fatal_error` through the qualified native bounded diagnostic/abort
path. This prepares one allocator startup dependency; full `erts_alloc_init`,
carrier operations and complete ERTS startup remain separate.

Qualified on 2026-11-28: both common objects build and pass strict compilation,
nonnative preservation and link-omission controls. All 51 signed fixtures and
three controls pass in one guest, including the retained mutex/worker handoff
and six terminal rejection cases. Both successful bootstrap fixtures release
exactly one remaining C allocation on exit. See the
[qualification and artifact identities](../reports/milestones/2026-11-28-erts-allocator-bootstrap.md).

## Acceptance

- Require explicit `--native-alcu-init` after native system allocation. Build
  actual `erl_alloc_util.o` and `erl_init.o` through generated upstream Make.
  Link both common entry points and real native ethread dependencies without
  replacement common symbols or unresolved strong imports. Omission controls
  must reject missing common, fatal-handler and ethread components.
- Preserve nonnative source by native-macro removal and comparison with the pin.
  Retain the native common fatal handler's operation/error context through the
  existing bounded diagnostic, including when diagnostic output fails. Do not
  enter stdio, crash-dump cleanup or finalizers from this terminal path.
- Initialize once on startup. Reject workers before reading startup's mutable
  state. Check null input and carrier-size rounding overflow before mutation.
- Prepare the mutex before changing pool/configuration state. Retain that owner
  through the infallible common initialization and commit; never reconstruct it
  or replay a failed prefix. Reentry terminates without replacing the owner.
- Exercise initialization, the largest representable rounding input, reentry,
  worker invocation, null/overflow input, mutex preparation failure and failed
  diagnostics in separate signed domains.
- Borrow the common mutex in a fixture through a real ERTS worker handoff,
  preserving the main stack argument through exact join. Release fixture events
  and thread-event state, then retain the common owner until normal C exit.
  Require one final C allocation release and zero remaining blocks.
- Run strict common-source compilation and the complete signed cohort with
  unchanged production deadlines and no case filtering. Preserve significant
  earlier gates separately from passing qualification.

The mutex's plain storage remains in the existing Rust-owned C heap until exact
worker drain and terminal C disposal. This adds no capability owner or cleanup
family. It does not qualify atom publication, carrier allocation/migration,
arbitrary enclosing lock/IRQ/signal contexts, physical domain retirement or
complete allocator/emulator startup.
