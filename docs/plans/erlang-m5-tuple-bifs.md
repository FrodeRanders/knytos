# M5 tuple/list BIFs and process-memory accounting

Select `--native-tuple-bifs` after `--native-process-values`. Qualify selected
real BIFs and logical memory accounting on the constructed unpublished
pseudo-process. Keep the PID invalid and the real process index empty.

## Acceptance

- Strict-compile complete `bif.c`, `erl_process_dump.c` and the fixture. Link an
  unwrapped retained consumer without strong imports. Five provider omissions
  remove all archive copies; preserve nonnative preprocessing of both modules.
- Check exact tuple/list values, empty and boundary cases, immutable inputs and
  invalid arguments through actual BIF calls. Verify copied dictionary pairs,
  tuple keys and values remain independent after worker source replacement.
- Check actual private-queue memory accounting against Process/heap/dictionary
  capacities and exact fragment-word deltas. Distinguish ERTS logical counts
  from kernel backing charges and physical retirement.
- Keep BADARG fragments owned through subsequent work and consuming cleanup.
  Reject fragment allocation at three operation boundaries without releasing
  accepted prefixes. Retain the complete graph, busy TSE and join owner on
  worker termination.
- Reject signal-in-transit accounting before queue observation/fetch. Check the
  actual opcode readiness predicate before trap-export mutation and retain
  unchanged caller storage on startup/worker rejection. Do not invent opcodes.
- Run all eight new signed-time fixtures, the focused group and all 413 fixtures
  plus three controls in a fresh SMP=2 rolling guest. Preselect 224 MiB: the
  preceding 192 MiB campaign left 19604 free 512-byte blocks. Keep the 256-slot
  policy, clock age and original deadlines. Inspect every stored payload,
  signed image, bitmap and preceding exact-root retirement receipt.

See the [contract](../reference/erts-tuple-bifs.md) and
[qualification](../reports/milestones/2026-12-03-erts-tuple-bifs.md).
