# ACPI namespace integration contract

Native AML evaluation is not implemented. This is the acceptance contract for adding it;
static firmware capture and driver resource validation already have separate
[platform boundaries](platform-discovery.md). Adding namespace support must feed
those boundaries rather than introduce management-specific discovery rules.

## Inputs and first supported operations

The interpreter must borrow the kernel's immutable captured DSDT and SSDTs in
XSDT order. It must not dereference firmware table pointers, load a second copy
from storage or search AML bytes for apparent resource constants. The initial
profile rejects dynamic table loading and unloading. Namespace objects and
returned buffers retain the interpreter and table-storage lifetime.

| Consumer | Required namespace result | Admission boundary |
| --- | --- | --- |
| Device enumeration | Hierarchical identity from `_HID`, `_CID`, `_UID`, `_ADR` and enabled parent/device `_STA` state | Namespace names and IDs do not create a capability principal or authorize device access. Missing, disabled, malformed and unsupported results remain distinct. |
| TPM resource discovery | Enabled `MSFT0101` device and complete `_CRS` memory/IRQ resources, reconciled with the selected TPM2 transport/start-method profile | Typed full spans, width, cache policy, locality/register geometry and interrupt topology precede driver access. Do not select FIFO/CRB from an address pattern. |
| PCI root identity | Supported `PNP0A08`/`PNP0A03` root, `_SEG`, `_BBN`, child `_ADR` and complete bridge topology | Reconcile with captured MCFG windows and bounded PCI enumeration. AML does not authorize arbitrary ECAM or PCI configuration access. |
| PCI interrupt routing | Complete `_PRT` entries and, where needed, interrupt-link `_CRS` resources | Resolve source/index, GSI, polarity and trigger into one validated route. No guessed GSI, first-wins conflict or implicit link reprogramming. |

Resource descriptors need a complete bounded parser, including dependent
alternatives, extended descriptors and conflicts, before a supported result is
published. An unsupported descriptor must not leave a usable prefix. The first
profile must state which descriptors and namespace object types it accepts.
If a platform requires link `_SRS`, `_INI`, `_REG`, power methods, notifications
or embedded-controller/GPE handling, qualify that operation before admitting the
platform. General sleep/shutdown (`_PTS`, `_S5` and related transitions) is a
separate lifecycle gate. Captured Arm PSCI does not implement these operations.

The [current-resource parser](acpi-resources.md) now validates complete buffers
for an explicit fixed-address/single-interrupt subset without allocation or
incremental publication. Unsupported descriptors and alternatives reject the
whole result. Its host tests cover captured Arm/x86 buffers; it has no native
interpreter or driver caller. The [routing decoder](acpi-routing.md) checks complete
copied `_PRT` packages with their context, tagged link names and exact descriptor
indices in host tests. Namespace resolution, resource-source paths, cross-device
aliases, topology reconciliation and native route admission remain separate gates.

## Executable firmware and resource authority

Namespace creation and apparently descriptive methods such as `_STA` and `_CRS`
can execute AML and access operation regions. Reads can acknowledge or clear
hardware state. Do not describe a query as pure merely because Knytos does not
intend to change a resource.

Every host callback needs a captured, typed resource owner with permitted span,
access width, direction, cache attributes and device/PCI identity. Region
creation does not itself grant authority. Reject arbitrary SystemMemory,
SystemIO, PCI configuration, embedded-controller or vendor-space accesses unless
the selected platform policy and an existing owner explicitly permit them.
Keep the broker's authority separate from namespace strings and AML-supplied
addresses. Resource methods return descriptions; validated driver preparation
still owns mappings, IRQs, DMA isolation and teardown.

One evaluation owner must retain the interpreter, pending work, exact resource
and root generations, borrows and original charges through confirmed completion
or cancellation. Timeouts cannot authorize replay of a method or hardware write.
If the engine cannot prove interruption/cancellation safe, fence the complete
accepted owner and reject further work rather than reset or destroy it. Run no
evaluation under registry, device-publication or unknown IRQ-mask guards. Callback
waits need the actual readiness source and one monotonic deadline; early boot
polling needs a concrete bounded terminal policy.

The FACS and ACPI global lock are live shared firmware state. A copied SDT does
not implement their synchronization or lifetime. Engines requiring that protocol
need a separately qualified owner and atomic access boundary; otherwise reject
that profile.

## Bootstrap placement and engine selection

The selected [bootstrap placement](../architecture/acpi-bootstrap.md) is a signed,
isolated EL0 domain embedded in the authenticated kernel image, available before
TPM-dependent custody and the ordinary service graph. Its public verifier cannot
depend on the operational artifact key whose selection needs that discovery.
Current early admission already owns fixture recipient material; splitting public
selection from custody remains required. The worker receives no keys or hardware
grants. A later domain could host broader evaluation through a scoped broker.
Both phases need bounded execution and complete ownership.
There is no unsigned bootstrap fallback or implicit permission to execute general
firmware methods in the kernel.

[uACPI](https://github.com/uACPI/uACPI) revision
`7b85651fb9c0d3f7c8a6c060a1788ce62ed56eaa` is the current host-evaluation candidate.
The [qualification probe](../../tools/aml-probe/README.md) pins the archive and
carries a small reviewed policy/cleanup patch. It is not a kernel or bootstrap
dependency. The current [Rust ACPI project](https://github.com/rust-osdev/acpi)
was compared at `8f187a917b646f81b6d7504946a1f69fc620985a`; configurable execution,
fallible-allocation and panic-free boundaries need more work there. No engine is
qualified for native admission. Avoid a new ad hoc AML interpreter or byte-pattern
`_CRS` scanner.

The [freestanding build gate](../../tools/aml-native/README.md) compiles all 18
engine units for both native architectures, checks the closed strong-import and
header boundary, ELF permissions and static-frame records, and rejects 14 control
builds. It executes no engine code. The separate [callback candidate](../../tools/aml-native/adapter.md)
resolves all required imports in both target links and passes sanitized host
execution with fixed storage, input-phase closure and sticky hardware denial.
Native clock/ownership integration, FFI layout, peak stack use, signed image and
bootstrap launch remain separate gates.

- Enforce instruction/loop, recursion/call-depth, object/heap and elapsed-work
  budgets inside the actual engine. A deadline checked only after evaluation
  returns does not bound an infinite AML loop. Allocation failure must reject
  without kernel panic or partially published authority.
- Specify synchronous/asynchronous callback behavior, locking/reentrancy and
  safe interruption. Bound namespace load as well as method execution. Retain
  accepted work when a callback or worker becomes uncertain.
- Inventory all host interfaces: table access, allocation, time, synchronization,
  memory, I/O ports, PCI configuration, events and logging. Default-deny missing
  callbacks and reject unsupported initialization rather than skipping it.
- Pin source provenance and build options; keep the engine behind the platform
  interface so parser choice does not spread raw handles or operation-region
  authority into management code.

## Current host candidate

The host probe consumes copied DSDT and ordered SSDTs with synthetic reduced
hardware bootstrap descriptors. Input bytes become read-only before execution;
all hardware callbacks reject, and the initial table-map phase closes after
pinning. It makes one bounded scalar/string/buffer/package query. `_CRS` output remains
raw observed bytes, without a resource grant. A separate bounded Rust parser
checks the supported descriptor subset in host tests; the probe does not
automatically validate or admit its output through that parser.
Package observations retain copied values and explicit AML name-path tags;
no live interpreter pointer escapes. No device enumeration or `_PRT` route is
admitted. Missing objects retain a distinct `not-found` reason and engine status.

An opt-in same-worker namespace mode now resolves tagged `_PRT` links through
the engine in the actual query's parent scope before reset. It copies bounded
ancestry, static status/default markers, root/link identities and their own
resource buffers. No further AML executes while those static observations are
collected: method-valued status/identity/resources, aliases, disabled ancestors
and unsupported identities reject the whole observation. This is a conservative
host profile, not general device enumeration or a native generation protocol.
The [probe contract](../../tools/aml-probe/README.md#same-worker-namespace-observations)
defines the additional graph limits and shared accounting. The
[namespace checkpoint](../reports/audits/2026-12-30-aml-namespace.md) includes the
production Rust parser bridge and keeps q35's existing allocation rejection open.

One cumulative budget covers initialization, table loading and the query.
Defaults are 100,000 dispatch checkpoints, 250 ms observed at checkpoints and
allocations, 16 method frames, 4 MiB live requested/header bytes, 4096 live and
100,000 cumulative allocations. Input tables have a separate fixed 1 MiB arena;
returned payload bytes are capped at 4096, with at most 1024 copied result nodes
and nesting depth eight. A parent independently terminates/reaps the
worker after three seconds. These host bounds are not native resource policy,
a hard bound on one C operation, or a physical cancellation receipt.

The local engine patch rejects malformed namespace prefixes, reports nested
method errors and checks dynamic table/notification opcodes before execution.
It also avoids an unattached disabled `_OSI` object missed by the pinned reset
walk. `_OSI` is absent and `_OS` identifies the probe. No automatic namespace
initialization is requested. Module-level AML still executes; queries can still
execute methods. Denied I/O, waits, sleeps, callbacks or budget exhaustion fence
the worker and cannot publish an earlier result or trigger method replay.

The [engine checkpoint](../reports/audits/2026-12-30-aml-engine.md) records host
cases and controls. Successful workers confirm engine heap disposal; errors
retain remaining process-owned RAM until exit. A host process is not a security
sandbox against arbitrary native-engine memory corruption. Implementing the
selected native placement, broader resource profiles, native parser integration
and the pre-key phase split remain qualification gates.

The [firmware checkpoint](../reports/audits/2026-12-30-aml-firmware.md) uses actual
DSDT bytes exported from the validated catalog during successful QEMU Arm and
Intel/AMD boots. Arm's 128 raw `_PRT` rows and four static link buffers are
observed under hardware denial. q35 `_SEG`/`_BBN` are absent; link resources/status
need PCI access and HPET status needs memory access. q35 `_PRT` reaches the
existing 4096-live-allocation cap. Its result remains rejected without a usable
prefix; no ceiling is raised here. Review complete namespace/return-copy overlap
and native admission before changing that policy. `_PIC`/`_INI`/`_REG` initialization
and native routing/device admission remain unqualified.

## Qualification gates

Use real captured DSDT/SSDT fixtures with stable identities alongside malformed
and adversarial AML. Check complete namespace/resource results, table order and
lifetime, integer/buffer bounds, loops/recursion/heap exhaustion, denied operation
regions, callback failure, worker loss, cancellation and no-replay behavior.
Verify that rejected evaluations publish no driver resource or partial route.

Then qualify TPM discovery and PCI routing on native guest execution for each
selected QEMU `virt`, q35 and SBSA profile, with independent firmware identities.
Physical platforms need their own evidence. Host parser success, a working static
SDT reader or an existing TPM transport fixture closes none of these gates.
Production admission remains subject to [security status](security-remediation.md).
