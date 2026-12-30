# AML engine candidate qualification, 30 December 2026

uACPI is the first host-evaluation candidate for Knytos namespace support. A
pinned, patched probe now loads DSDT and ordered SSDTs, enforces cumulative
budgets and denies hardware access. Thirty-seven synthetic cases, six controls
and four source/launcher tests pass. No interpreter is linked into the kernel
or bootstrap, no device resources are admitted, and production custody remains
gated. The next acceptance step is actual captured firmware, complete resource
validation and native bootstrap placement.

This checkpoint starts at `2b2d2a59`. The
[living contract](../../reference/acpi-namespace.md#current-host-candidate) and
[probe instructions](../../../tools/aml-probe/README.md) define the profile.
[Archived results](evidence/2026-12-30-aml-engine/qualified/results.json) identify
the exact source, patched engine, generated AML and host binary. Captures have
[checksums](evidence/2026-12-30-aml-engine/SHA256SUMS).

## Engine decision

| Source inspected | Useful boundary | Decision and limitation |
| --- | --- | --- |
| [uACPI `7b85651f`](https://github.com/uACPI/uACPI/tree/7b85651fb9c0d3f7c8a6c060a1788ce62ed56eaa) | Configurable per-While timeout and method-call depth; fallible allocator and host access callbacks; table, namespace and resource APIs. | Candidate for restricted host evaluation. These interfaces still need cumulative dispatch/storage policy, strict load failure and explicit host authority. Global engine state requires serialized ownership or a containing domain; this probe uses one process per evaluation. |
| [Rust ACPI `8f187a91`](https://github.com/rust-osdev/acpi/tree/8f187a917b646f81b6d7504946a1f69fc620985a) | Integrated Rust AML interpreter and a fixed 1000-frame method-stack bound. | Not selected for this probe. The inspected interpreter retains ordinary infallible vector/Box growth and panic paths; operation/time accounting and panic-free interpretation remain listed work. No Rust-engine runtime or exploit qualification is claimed. |

This is a fit decision for the current host contract, not a general claim that
C or Rust is intrinsically safer. Both engines require a Knytos-specific
execution, storage and resource boundary. uACPI's MIT notice is retained beside
the [local patch](../../../tools/aml-probe/engine.patch).

## Findings and implementation

A per-loop clock timeout does not establish one budget across table loading,
nested calls and a later query. The adapter now shares dispatch, elapsed-work,
call-depth and allocation limits across that complete operation. Its checkpoint
runs in the actual interpreter dispatch loop. Native host MMIO helpers are
explicitly overridden; they cannot fall back to volatile access.

The pinned engine's default namespace loader continues after individual table
errors, and its unwind policy can continue table-level code after a child
method error. Controls reproduce a returned value of 42 from earlier valid
names after malformed DSDT, a later malformed SSDT and a nested module-method
failure. The local profile rejects the entire load and latches method errors;
no earlier value can become an accepted observation. This is a demonstrated
policy mismatch for Knytos admission, not attribution of an existing OS exploit.

Table-installation policy alone is insufficient to reject every dynamic-load
attempt: a lookup can fail or select an already installed table before installing
anything. The probe checks `Load`, `LoadTable`, `Unload`, `DataTableRegion` and
`Notify` at decoding. Table views are pinned before the initial map phase closes;
subsequent mappings and native MMIO, ports, PCI, IRQ, worker, firmware-request,
sleep/stall and would-block semaphore callbacks reject. A private table address
used as a memory operation region also rejects. Input bytes are host-protected
read-only before execution.

With `_OSI` disabled, the pinned initializer still constructs an owning object
but does not attach it. The reset walks the namespace tree and misses that
object. The actual allocation tracer retains 144 requested/header bytes after
an otherwise successful reset on this host. A control restoring that construction
reproduces the retention; skipping the disabled object's construction restores
zero-live-byte/count success. `_OS` identifies this probe rather than inheriting
a Windows string. This is a candidate-library cleanup correction, not a change
to Knytos' current native cleanup families.

One host process retains all engine/input/output/accounting state. A query runs
once, and only complete load, query and local cleanup can publish its copied
result. Failure retains remaining process RAM through exit without method replay.
The parent retains and reaps timed-out/interrupted children. There are no device
grants or accepted remote callbacks in this profile. Process exit is not a
physical-release receipt or a security sandbox against native-engine corruption.

## Qualification

The final campaign uses Apple Clang 21.0.0 (`clang-2100.5.3.3`), ACPICA iASL
20260408, AddressSanitizer and UndefinedBehaviorSanitizer on the AArch64 macOS
host. C compiler warnings are denied; intentional adversarial ASL diagnostics
are retained. Synthetic reduced-hardware bootstrap descriptors
reference copied AML inputs; no real FADT power/register policy is exercised.

- Thirty-seven cases check scalar, empty buffer, ID/status and raw `_CRS` output;
  explicit OS identity and absent `_OSI`; no implicit `_INI`/`_REG`; SSDT order
  and reverse order; method and table-load loops with a frozen engine clock;
  shared dispatch and elapsed-work limits; recursion and startup/large allocation
  denial; memory read/write, table-address alias, I/O and PCI denial; sleep/stall,
  dynamic table variants, data-table regions, notifications and waits; malformed
  DSDT/later SSDT/nested method rejection; checksums and table-count limits.
- Six controls restore stock dispatch/error behavior or the disabled `_OSI`
  construction. Without dispatch accounting, a nominal one-step budget returns
  42. A frozen-clock loop reaches the independent cumulative allocation bound;
  it is not reported as an unbounded hang. The three invalid-prefix controls
  return 42 without strict error handling. The cleanup control retains 144 bytes.
- Four tooling tests use real Git objects, file snapshots and child processes. Dirty checkout
  edits/untracked files cannot enter an archived pinned build; a changed archive
  digest rejects. Supplied input bytes and identities survive later caller-file
  changes; oversized inputs reject. Timeout and interruption terminate and reap
  the actual child. The file frontend also evaluates three privately snapshotted
  DSDT/SSDT inputs in order and returns 12.
- Workspace formatting, diff checks and two manual cross-reference passes pass.
  The full host suite and native QEMU/kernel regressions are not rerun: OS runtime
  code and its dependencies are unchanged in this batch.

Final host probe SHA-256:
`bcfa4d9ab9d57aaf91b8e685af3f5578b27f6a61bccf9df0c6fc943defbb9bd5`.
The upstream archive SHA-256 is
`6668e4b98e151ef1684843f4a4c483bc5be293c7d156babe5079886a3c732743`.
Patched engine and generated table identities are in the archived results.

Limits were set before the final campaign: 100,000 dispatch checkpoints, 250 ms
checked at dispatch/allocation and before publication, 16 method frames, 4 MiB
live requested/header bytes, 4096 live and 100,000 cumulative allocations, 1 MiB
input arena, 256 AML tables, 64 KiB per table, 4096 returned bytes and a separate
three-second worker bound. Dispatch checkpoints do not bound the cost of one
C operation. These are host defaults, not OS admission ceilings or real-time
proofs. Leak-only sanitizer reporting is disabled for deliberately retained
failure workers; successful workers independently require actual zero live
engine allocations and bytes.

## Separate preflights and remaining gates

Initial harness expectations omitted the returned string terminator and used an
incorrect expected IRQ descriptor encoding. Original captures are preserved;
the final expectations follow the API and compiled fixture. A later successful
query exposed the disabled `_OSI` retention. One control initially expected a
worker timeout, but its independent cumulative-allocation bound terminated the
loop earlier; the final control verifies that observed bound without extending
its deadline. Expanded fixture preflights also used reserved ASL method names
and an invalid `Unload` operand. These failed before AML execution and were
corrected. Intermediate sources are not all available; their diagnostics and
source hashes do not qualify final source.

No actual firmware blob, native Knytos AML execution, concurrent/reentrant engine,
full `_CRS`/`_PRT` result parser, resource broker, hardware lifecycle, FACS/global
lock or physical platform is qualified here. The kernel AML module remains a
placeholder. Native integration must consume the existing captured catalog and
resolve authenticated pre-key bootstrap placement, execution preemption and
complete retained-owner behavior before TPM-dependent release. Host file input
and synthetic FADT descriptors must not become an alternative boot authority.
Earlier platform/timing/cleanup incidents remain open in the security ledger.
