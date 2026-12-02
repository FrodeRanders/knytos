# M5 native empty VM tables

Select `--native-table-core` after `--native-atom-core`. Share the next five
actual `erl_init` constructors: exports, records, modules, registration and the
message-reference pool. Keep managed participants and interpreter execution
unstarted.

## Acceptance

- Compile complete export, record, module, registration, message, index and
  startup modules and the fixture with strict warnings. Preserve nonnative
  source behavior and require omission of each actual provider to reject.
- Fence constructors before mutation. Distinguish accepted staging locks,
  hashes, directories, old-code locks, registration hash and message pool.
  Read only completed prefixes; retain all accepted resources on rejection.
- Check the original callbacks, limits and empty structures for all three code
  indices, registration and scheduler pool. Use actual export/record/module
  lookups from a native worker and retain an actual allocator-fallback message
  reference through exact join and explicit release. Preserve earlier snapshots.
- Exercise repeat, worker, prerequisite and direct constructor-order rejection;
  inject actual lock, hash/directory and pool allocation failures. Managed
  registration remains rejected. Logs and aborts do not prove root retirement.
- Run eighteen new cases, then all 303 fixtures and three controls in a fresh
  SMP=2 rolling guest. Preselect a 128 MiB disk: the previous 112 MiB campaign
  left 24125 free 512-byte blocks, leaving little margin for eighteen images.
  Keep the existing policy and original deadlines. Verify signed images, every
  persisted payload, exact bitmap and confirmed retirement between generations.

Success emits INFO `erts.startup.tables`. General table mutation, process/port
registration, scheduler pool consumption, message delivery, BIF execution,
driver/interpreter initialization, BEAM execution and orderly OTP shutdown remain open.

The [BIF metadata continuation](erlang-m5-bif-core.md) initializes startup traps,
process-info keys, native OS identity and the disabled dynamic-loader backend.
