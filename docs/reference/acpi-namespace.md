# ACPI namespace integration contract

AML evaluation is not implemented. This is the acceptance contract for adding it;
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

If discovering the TPM requires AML before key release, the interpreter cannot
exist only in an encrypted service image unlocked by that TPM. Resolve this
cycle before selecting placement. A measured and authenticated bootstrap
component could run a restricted interpreter with explicit region policy;
a later scheduled domain could host broader evaluation through a scoped resource
broker. Either placement still needs bounded execution and complete ownership.
There is no unsigned bootstrap fallback or implicit permission to execute general
firmware methods in the kernel.

Evaluate a maintained engine, including [uACPI](https://github.com/uACPI/uACPI)
and the current [Rust ACPI project](https://github.com/rust-osdev/acpi), against
the requirements below before pinning a revision. No engine/dependency is
selected yet. Avoid a new ad hoc AML interpreter or byte-pattern `_CRS` scanner.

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
