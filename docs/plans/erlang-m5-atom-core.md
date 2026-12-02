# M5 native atom initialization

Select `--native-atom-core` after `--native-code-foundation`. Run actual
`init_atom_table` with the generated predefined names and original atom/literal/
binary/index/hash constructors. Qualify startup insertion and worker lookup.

## Acceptance

- Compile complete atom, binary-bitstring, message and index modules plus the
  generated atom-name module and fixture with strict warnings. Preserve
  nonnative source behavior and require actual provider omissions to reject.
- Permit the existing common static heap factory only: validate mode/capacity
  before mutation or reference-counted binary allocation; reject growth and
  process/message factories before entering uninitialized cleanup paths. Keep
  the actual fixed-factory cursor and on/off-heap binary constructors.
- Fence atom initialization before mutation; distinguish the rwlock, hash,
  directory, accepted atom records, literal registrations and published indices.
  Keep hash-owned atoms when index-segment allocation rejects, and preserve
  the literal lock/private record prefix when actual literal growth rejects.
- Check every generated predefined name/index and literal-tagged bitstring.
  Exercise startup ASCII/UTF-8/long-name insertion, duplicate lookup and rejected
  encoding/length without mutation. Read atoms through a native worker's real
  rwlock and exact join. Managed registration and worker atom insertion still reject.
- Exercise actual fixed-factory zero/inline/reference-counted binary boundaries
  with one complete owner through exact joins and explicit reference release.
  Reject invalid factory mode/capacity before accepting new backing.
- Run fifteen new cases, then all 285 fixtures and three controls in one fresh
  SMP=2 rolling guest. Preselect a 112 MiB disk: the previous 96 MiB campaign
  left 8252 free 512-byte blocks, insufficient for fifteen additional images.
  Keep policy and original deadlines. Verify every persisted payload, expected
  signed image and exact bitmap, and confirmed retirement between generations.

Success emits INFO `erts.startup.atoms`. Managed atom creation, general factory
growth/cleanup, interpreter/BEAM execution and orderly OTP shutdown remain open.
The [empty VM table continuation](erlang-m5-table-core.md) initializes exports,
records, modules, registration and the message-reference pool.
