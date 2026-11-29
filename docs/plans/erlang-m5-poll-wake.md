# M5 native poll wake and local allocator stop

Implement native ownership for the upstream I/O interrupt interface and execute
actual common scheduler poke and local adaptive-fit stop. Full descriptor I/O
and deferred/pool reclamation remain independent integration gates.

Qualified on 2026-11-29: strict native/fixture builds, common source
preservation, retained consumers and three omission controls pass. All 94 signed
fixtures and three controls pass. All 121 payloads and the exact bitmap verify
on the existing explicit 32 MiB disk, leaving 23611 free blocks. See the
[qualification](../reports/milestones/2026-11-29-erts-poll-wake.md).

## Acceptance

- Require explicit `--native-poll-wake` after adaptive-fit startup. Select the
  actual native platform object through generated upstream Make; compile it
  and the actual fixture under C11/`-Wextra`/`-Werror`. Preserve nonnative common
  allocator source and retain strict common-object qualification.
- Retain actual native init/wait/close/interrupt and common poke/stop consumers.
  Reject native, common and ethread omissions. Accept no unresolved strong
  imports or replacement common allocator/driver providers.
- Prepare the holder's sole event before publishing it. Require zeroed, unique
  caller storage, retain it through every producer/waiter borrow, and close only
  with exclusive lifetime access. Preparation failure leaves it empty; rejected
  close keeps the complete owner. Do not adopt a scalar capability or CQ.
- Exercise latched set/clear, wake-before-wait, timeout rounding, one deadline
  across unrelated CQ hints, cross-worker publication and exact join. The
  production wait uses the actual registered native event. Fixture timing only
  injects bounded unrelated hints; it does not prove waiter registration.
- Invoke the actual common scheduler-poke helper with a caller-owned argument
  record containing the real wake owner, without installing a fake scheduler,
  pollset or thread-progress participant. Interrupt readiness grants no I/O
  completion, reclamation or physical-release authority.
- Require external quiescence before common stop. Reject stopped instances,
  pooled/deferred/fixed/thread-specific state and custom release callbacks;
  inspect all live-block counters before release. Destroy the mutex while every
  carrier is still owned; busy failure must leave the stopped flag and carriers
  unchanged. Use the known local system release suffix, clear the main carrier
  pointer and retain the stopped fence. Guards do not replace synchronization.
- Execute actual local stop on startup and a worker. Release instance mutexes
  and carriers before C exit, retain the global utility mutex through worker
  drain, and observe exact release counts and no remaining C heap blocks.
- Cover injected event preparation/close rejection, invalid interruption,
  signal/reset failure, worker wait rejection, busy/repeated stop, injected live
  counter/pool/deferred/backend markers and failed diagnostics. Preserve prior
  owners and snapshots, admit no failing-stack release/finalizer, and observe
  terminal whole-domain abort for fatal cases. Injected state is not an actual
  block allocation, active-waiter close or distributed pooled-work experiment.
- Run the complete signed campaign without filtering or extended deadlines,
  using the existing explicit 32 MiB disk and reviewed 128-slot deployment
  policy. Verify every payload, allocation disjointness and the exact bitmap.

The wake owner is an interrupt source, not a descriptor/driver poll backend.
Full check-I/O, standard poll-thread association, managed progress, actual block
allocation, pooled/deferred cleanup and complete ERTS startup remain open. No
new capability owner, cleanup family or runtime ABI is introduced.
