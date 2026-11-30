# M5 integrated native early initialization

Select `--native-early-init` after `--native-sys-init`. Replace the native
`early_init` terminal stop with a single guarded sequence through the actual
allocator, I/O, progress/queue/utils, late-thread, system-argument/environment and
platform constructors, followed by the actual upstream tail defaults. Preserve
the original unavailable CPU-discovery result. This is the fixed native profile
in [the contract](../reference/erts-early-startup.md), not whole VM startup.

The [qualification](../reports/milestones/2026-11-30-erts-early-init.md) passes
the focused 21-fixture prototype and the fresh unfiltered 191-fixture campaign,
each with three controls. All 218 stored payloads and the exact bitmap verify
on the existing explicit 64 MiB disk. Managed participants and VM/BEAM boot
remain open.

## Acceptance

- Compile whole touched common modules, actual ETS/distribution data providers,
  the native profile and fixture with strict warnings. Retain generated Make
  selection, nonnative source preservation, pinned data-provider identity and an
  unwrapped linked consumer. Remove each of ten selected providers from every
  archive containing it and require the expected unresolved-symbol diagnostic.
- Validate the complete argument vector before mutation. Prove that the same
  pointer slots pass through both common parsers and the system-argument hook,
  with cleared NULL tails. Overwrite the caller's original string storage after
  return and verify the runtime's program name still borrows canonical static
  bytes. Preserve copied emulator arguments and the remaining scheduler options.
- Require a single startup attempt in the correct order. Exercise repeat,
  worker, altered-profile, invalid-count and preexisting-prefix rejection.
- Inject rejection before actual check-I/O, progress, ethread late initialization
  and platform initialization. Observe exact phases, unchanged pointer slots and
  heap bytes/blocks since each boundary, dirty tail defaults and accepted timer
  retention where I/O is available. Keep the complete operation through terminal
  abort without finalizers; these controls do not simulate physical exhaustion.
- After the integrated entry returns, exercise a real timer through native
  poll registration/wait/result/deletion, then an actual worker reading the
  signed environment and balancing unmanaged references. End event/payload
  borrows with exact join. Verify the managed roster remains unregistered and
  its current value unchanged. Clear environment and close native transient
  resources before normal C exit.
- Run the ten new cases in a focused prototype, then all 191 M5 fixtures and
  three controls in one fresh guest. Use the existing explicit 64 MiB disk and
  reviewed 256-slot/3072-ordinary-CQ campaign policy, 5000 ms clock sample age,
  180-second boot and 60-second case deadlines. Inspect all 218 persisted
  payload hashes and the exact reachable allocation bitmap after the run.

Success emits INFO `erts.startup.early`. Independent logging capture, per-source
files and network sinks remain in [the logging plan](userspace-logging.md).
[Qualification](../reports/milestones/2026-11-30-erts-early-init.md) records the
executed scope and remaining VM gates.
