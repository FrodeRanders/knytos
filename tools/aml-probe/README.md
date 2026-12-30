# Host AML qualification probe

This tool evaluates the pinned uACPI candidate against Knytos' first restricted
namespace profile. It is not linked into the kernel, signed bootstrap or service
bundle. Results are observations, not admitted device resources. The
[namespace contract](../../docs/reference/acpi-namespace.md) retains the native,
bootstrap, operation-region and lifecycle gates.

Use a local Git repository containing the commit in `source.lock`. The runner
reads that commit with `git archive` and verifies the entire archive's SHA-256;
checkout edits and untracked files cannot enter the build. There is no automatic
network fetch. A first local clone can be created with:

```sh
git clone https://github.com/uACPI/uACPI.git .dependencies/uacpi-evaluation
```

Clang with AddressSanitizer/UndefinedBehaviorSanitizer, `patch`, Python 3.11+
and ACPICA `iasl` must be installed. Run the synthetic qualification campaign in
a fresh output directory:

```sh
python3 -B scripts/run-aml-probe.py \
  --source .dependencies/uacpi-evaluation \
  --output target/aml-probe-qualification --controls
```

To inspect supplied captured tables, pass one DSDT, ordered SSDTs and an absolute
method/object path. This file frontend is an offline fixture interface; it is
not an alternative boot-discovery path.

```sh
python3 -B scripts/run-aml-probe.py \
  --output target/aml-probe-query --dsdt /path/to/DSDT.aml \
  --ssdt /path/to/SSDT0.aml --method '\_SB.TPM0._CRS'
```

Supplied tables are bounded, privately copied and hashed before worker admission;
later caller-file changes cannot alter the recorded input identity.
The output directory retains source/binary/input identities, compiler versions,
patched sources, observations and diagnostics. Failures do not become accepted
results through a missing marker or a worker timeout. The runner terminates and
reaps its worker on timeout or interruption. ASan/UBSan remain enabled; leak-only
sanitizer reporting is disabled because terminal workers intentionally retain
remaining engine state until process exit. Successful evaluation must instead
pass explicit zero-live-allocation and zero-live-byte checks after engine reset.

## Restricted profile

The adapter copies checksum-valid, complete 36..65536-byte DSDT/SSDT inputs into
a private 1 MiB arena. At most 256 AML tables are accepted. It marks that arena
read-only with host page protection before execution, and supplies synthetic
RSDP/XSDT/reduced FADT descriptors that reference only these copies. It does not
use a real FADT's hardware registers or prove an ACPI boot profile. Host pages
must divide the 1 MiB arena and satisfy its 16 KiB alignment; other layouts reject.

All AML tables are pinned before the initial table-map phase closes. Later
memory mappings, native MMIO, I/O ports, PCI configuration, IRQs, firmware requests,
workers, sleeps, stalls and would-block semaphore calls reject. A table address
cannot be reused as an operation-region mapping. `Load`, `LoadTable`, `Unload`,
`DataTableRegion` and `Notify` reject at opcode decoding, independently of table
installation callbacks. `_OSI` is absent and `_OS` is `Knytos AML probe`; no
Windows interface profile is inferred. Namespace initialization is not requested;
loading still executes module-level AML and method queries can execute code.

One budget covers initialization, all tables and the query: 100,000 dispatch
checkpoints, 250 ms between checkpoints/allocations, 16 method-call frames,
4 MiB of live requested heap plus allocation headers, 4096 live allocations and
100,000 cumulative allocations. Input storage has its separate fixed arena.
These are host defaults, not kernel admission limits. The three-second parent
worker bound is independent. A dispatch count is not an AML opcode count or an
instruction-cost proof: an individual C operation can run between checkpoints.
Process termination supplies no physical cancellation or native cleanup receipt.

The adapter makes one query and copies its complete result into fixed owned
storage before releasing the engine borrow. Publication requires complete
load/query/cleanup success. Integers, strings, buffers and nested packages are
supported, with at most 4096 aggregate payload bytes, 1024 nodes and depth eight.
Strings include their terminator in the hex view and explicitly mark AML name
paths; those paths are descriptions, not live object handles or device authority.
Unknown types and any aggregate limit reject without publishing a prefix.
Missing queried objects retain the distinct `not-found` reason and engine status.
Enumeration, hierarchical device admission and complete `_CRS`/`_PRT`
resource validation are not implemented. Raw `_CRS` bytes do not grant MMIO or IRQ
authority. Errors retain remaining process-owned RAM, forbid replay and publish
no partial query value. The host process is not a security sandbox for arbitrary
native-engine memory corruption.

## Reviewed local engine patch

`engine.patch` adds a dispatch checkpoint, opcode policy, sticky method-error
reporting and complete namespace-load rejection. These are required even when
an engine has its own per-loop timeout: loading an earlier valid namespace
prefix after an error is unsuitable for Knytos device admission.

It also avoids constructing an unattached `_OSI` object when that predefined
method is disabled. At the pinned revision the normal tree-only reset misses
that object; the control retains 144 counted bytes on the qualified host.
The profile sets an explicit `_OS` string. These local changes are not claimed
upstream or qualified for concurrent/native kernel use.

Mutation controls restore stock dispatch/error handling while retaining the
host identity/cleanup patch. They demonstrate a bypassed one-step budget and
accepted prefixes after malformed DSDT, later SSDT and nested module-method
errors. A frozen-clock loop reaches the independent allocation/deadline bound;
no unbounded-hang claim is made. A separate control restores the disabled `_OSI`
retention. The pin's MIT notice is retained in `LICENSE.uacpi`.

## Native-captured firmware

Use `--acpi-capture-test` with the Arm or x86 boot runner to export DSDT and SSDTs
from the kernel's already validated immutable catalog. This explicit native
fixture is excluded from minimal mode. The normal selected regressions still
must pass. The exporter never executes AML or follows physical firmware pointers.

```sh
scripts/run-aarch64.sh debug --tests --acpi-capture-test --smp 4 \
  --timeout 180 --no-network --fresh-storage --instance aml-capture
python3 -B scripts/extract-acpi-capture.py \
  --diagnostics target/boot-diagnostics/ACTUAL-RUN --output target/aml-tables
python3 -B scripts/run-aml-firmware-test.py \
  --capture target/aml-tables --output target/aml-firmware-observations
```

The extractor requires a successful native diagnostic and matching serial/kernel
artifact identities, complete ordered framing, exact offsets and byte counts,
and checksum-valid table bodies. It hashes the copied bytes and publishes its
manifest last. Tables cannot be inferred from silence, a partial UART line or an
earlier valid prefix. This is diagnostic provenance, not hardware authentication.

The firmware matrix checks the selected QEMU Arm and Intel/AMD q35 captures under
the unchanged hardware-denied host profile. Arm exposes 128 raw routing rows and
four static link resource buffers. q35 `_SEG`/`_BBN` are absent, link queries need
PCI access, HPET status needs memory access, and `_PRT` reaches the existing 4096
live-allocation cap. Those rejections publish no partial value; x86 routing
remains unqualified under this budget. No budget or hardware permission is
expanded to obtain a passing repeat. `_PIC` and namespace initialization are not
invoked, so raw routing observations are not an admitted native interrupt mode.
