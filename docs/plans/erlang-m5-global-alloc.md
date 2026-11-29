# M5 real early allocator bootstrap

Execute the actual common early-init prefix through `erts_alloc_init`, using a
reviewed native headless configuration. Keep later I/O, scheduler creation,
managed progress and coordinated halt as separate integration stages.

## Acceptance

- Require explicit `--native-global-alloc` after terminal exit. Preserve the
  nonnative common early-init and allocator sources; build the whole unchanged
  async module for its real configuration storage. Check native adapter and
  actual fixture under C11/`-Wextra`/`-Werror`.
- The native adapter supplies private mutable argument slots with static
  strings. Actual common parsers select one normal, one dirty CPU and one dirty
  I/O scheduler in configuration, zero async workers, local thread-safe
  allocators, disabled fixed/tagged/pool/thread-specific profiles and bounded
  initial carriers. These are configuration counts, not running schedulers.
  Do not synthesize an allocator table, scheduler record or provider global.
- The real prefix performs CPU, term, native thread/clock, progress and process
  pre-initialization, publishes parsed scheduling configuration and executes
  `erts_alloc_init`. Bound argument count/string lengths before common copying.
  Check startup identity before reading mutable phase state; reject replay.
  The allocator itself requires the active prefix and rejects repeat/worker
  entry before registration or table mutation. Reject unsupported allocator
  profiles before utility/table publication.
- Defer common term-printer installation until the later startup stage that
  supplies its distribution/port/code state. Keep the existing unsupported
  conversion behavior and bounded terminal diagnostics. The native C launch
  contract has no environment: explicit host lookup reports absence without
  modifying output storage and never imports the build host's environment.
- Retain consumers of the real bootstrap/prefix/global initializer and scheduler
  preallocator. Reject omission of native, async, common-init, CPU and native
  pre-init providers. Allow no unresolved strong import or dummy provider.
- Execute real global table publication and the real scheduler-preallocator
  constructor. Inspect actual local allocator state. Use typed allocation,
  resize and free on startup and a worker; failed resize must retain usable
  original data/backing. Exact join ends the worker's argument/block borrow.
- Retain the complete runtime-lifetime bootstrap prefix through normal C exit
  after worker drain. Its owned C allocation list disposes plain backing with
  zero remaining blocks. This does not stop an initialized managed runtime or
  prove TSD retirement, pooled cleanup or physical release.
- Reject repeated startup and worker startup with unchanged tables,
  registrations, payload and backing. Inject allocator-key and first-carrier
  preparation failure: preserve the complete prefix, partial constructor and
  prepared mutex through one bounded report and domain abort, with no replay,
  failing-stack cleanup or finalizer. Injection is not actual mapping failure.
- Grant the bootstrap fixtures the signed `time=call` authority required by
  actual native clock pre-initialization, using the existing scoped RPC owner.
  Keep the five-second sample-age policy and original observation deadlines.
- Run the complete signed campaign with the reviewed 128-slot deployment policy,
  explicit 32 MiB disk, no filtering and unchanged deadlines. Inspect every
  persisted payload, disjoint allocations and exact reachable bitmap.

The public native bootstrap exposes the reviewed profile; the common prefix is
an internal adapter boundary with borrowed private arguments. Full native
`early_init` still rejects continuation after this prefix. Runtime configuration
and pre-initialized progress do not establish a running scheduler, timer service,
I/O backend or grace period. No capability owner, ABI, persistent format or
cleanup family is added.

## Qualification

The [2026-11-29 qualification](../reports/milestones/2026-11-29-erts-global-alloc.md)
passes 123 signed fixtures and three controls, including cases 193–197 and all
prior cases without filtering. Five host omission controls reject missing real
providers. Nonnative common source is preserved and async source is unchanged.
The normal domain releases 21 retained C blocks with zero remaining blocks
after exact worker drain. All 150 persisted payloads, disjoint allocations and
the exact bitmap verify on the explicit 32 MiB disk, leaving 9512 free blocks.
The reviewed 128-slot policy and original deadlines are unchanged. Four failed
development runs and earlier compilation/link inventories remain separately
recorded. Later startup and runtime shutdown gates above remain open.
