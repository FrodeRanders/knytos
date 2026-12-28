# Platform discovery boundaries

Incomplete AML and device-tree support is a general platform limitation. TPM
integration exposes it; it does not create it. Current operational boots use
ACPI table readers and a limited set of qualified machine profiles. A successful
boot or a TPM transport test does not establish general Arm/server discovery.

## Current coverage

| Surface | Implemented boundary | Remaining limitation |
| --- | --- | --- |
| Limine and ACPI catalog | Boot responses, XSDT catalog and subsystem-specific SDT readers. PCIe uses MCFG; Arm startup uses readers for interrupt, serial, timer, PSCI and IOMMU information. | Firmware backing, field bounds, duplicate resources, required/optional distinctions and every caller's fallback policy require explicit qualification. |
| ACPI device namespace | `environment/acpi/aml/mod.rs` is a placeholder. | No general AML namespace evaluation, device `_HID`/`_CID`/`_STA`/`_CRS` discovery, dynamic resource methods or general power methods. Static SDT support does not supply these operations. |
| Device-tree kernel environment | `environment/devicetree.rs` is a stub; its PCIe branch is `todo!`. | The Cargo feature is not an implemented operational DT boot profile. A narrow parser for one TPM resource does not implement PCI, interrupt routing, bus translation or device lifecycle generally. |
| TPM | The x86 kernel fixture discovers direct CRB through one validated TPM2 table. The shared FIFO engine has a narrow QEMU Arm FDT parser. | FIFO kernel discovery, Arm MMIO/barriers/clock ownership, ACPI namespace resources and firmware-mediated start methods remain separate integration gates. Host-driven MMIO does not qualify guest execution. |
| Runtime firmware services | Generic `environment/arm_smc` and `environment/uefi_rts` modules are empty. Specific PSCI calls exist elsewhere. | Do not infer general SMC/FF-A or UEFI runtime-service support from a working shutdown primitive. |

The current compile-time ACPI/DT exclusivity is a project constraint, not a
claim that firmware standards universally forbid exposing both descriptions.
Supported boot profiles and their authoritative input must be selected
explicitly. A rejected description must not trigger access through another
description or a guessed QEMU address.

## Platform assumptions requiring review

The Arm GIC path still has QEMU `virt` distributor/redistributor defaults when
discovery returns no bases. GICv2m availability is inferred from a familiar GIC
distributor address, with a fixed MSI-frame address. Redistributor layout and
the timer PPI also retain profile assumptions. These are not general server
hardware contracts. The MADT GIC/ITS reader additionally needs a complete audit
of short entries, entry boundaries and missing-versus-malformed outcomes before
an independently qualified fallback policy is possible.

These observations identify unfinished coverage, not an exercised exploit or
an established cause of a historical failure. Firmware is part of the current
trusted boot environment. Incorrect resources can nevertheless direct early
privileged MMIO to the wrong device and undermine the intended isolation model.
Treat validated discovery as part of production admission, not merely a
portability convenience.

## Work order and acceptance

1. Define the authoritative description and required resources of each supported
   profile. Bound the complete captured table/blob and every entry before reads;
   reject malformed, conflicting or missing mandatory descriptions before MMIO,
   IRQ/DMA publication or key release. Replace implicit GIC/MSI defaults with
   captured validated metadata or an explicitly selected fixture contract.
2. Carry typed device identity, physical span, access width, cache attributes,
   interrupt topology and original backing ownership through driver preparation.
   Keep unsupported resources disabled. An address or a platform-looking name is
   not proof of device class, DMA isolation or safe reset.
3. Implement a bounded operational DT profile where required: root and bus cells,
   checked `ranges`, enabled ancestors, interrupt parents/maps and device-specific
   register contracts. Qualify it independently of the ACPI route. The TPM parser
   intentionally accepts only direct-root resources or one specified simple-bus
   translation; it rejects deeper/ambiguous layouts.
4. Define the required ACPI namespace/method subset before choosing an AML
   implementation. General AML is a larger interpreter and lifecycle boundary:
   execution/storage budgets, blocking/IRQ context, operation-region access,
   synchronization, resource changes and power sequencing need contracts. A
   byte-pattern search for `_CRS` is not namespace evaluation.
5. Test positive and malformed descriptions, unsupported interfaces, conflicting
   sources, resource aliasing and lifecycle failures on each claimed profile.
   QEMU `virt`, SBSA and physical machines are separate qualification scopes.
   Boot completion does not close unsupported dynamic discovery or recovery.

The immediate security priority is required-resource validation and removal of
implicit unsafe fallbacks. Full AML support is necessary only for profiles whose
required devices/methods need it; it is not a prerequisite for every static SDT
reader. [Security status](security-remediation.md) keeps production gates open.
