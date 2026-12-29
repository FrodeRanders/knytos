# Platform discovery boundaries

Incomplete AML and device-tree support is a general platform limitation. TPM
integration exposes it; it does not create it. Current operational boots use
ACPI table readers and a limited set of qualified machine profiles. A successful
boot or a TPM transport test does not establish general Arm/server discovery.

## Current coverage

| Surface | Implemented boundary | Remaining limitation |
| --- | --- | --- |
| Limine and ACPI catalog | Boot responses, XSDT catalog and subsystem-specific SDT readers. PCIe uses MCFG; Arm startup uses readers for interrupt, serial, timer, PSCI and IOMMU information. GIC uses the bounded profile below. | General catalog/backing validation, remaining readers, required/optional distinctions and every caller's fallback policy require explicit qualification. |
| ACPI device namespace | `environment/acpi/aml/mod.rs` is a placeholder. | No general AML namespace evaluation, device `_HID`/`_CID`/`_STA`/`_CRS` discovery, dynamic resource methods or general power methods. Static SDT support does not supply these operations. |
| Device-tree kernel environment | `environment/devicetree.rs` is a stub; its PCIe branch is `todo!`. | The Cargo feature is not an implemented operational DT boot profile. A narrow parser for one TPM resource does not implement PCI, interrupt routing, bus translation or device lifecycle generally. |
| TPM | The x86 kernel fixture discovers direct CRB through one validated TPM2 table. The shared FIFO engine has a narrow QEMU Arm FDT parser. | FIFO kernel discovery, Arm MMIO/barriers/clock ownership, ACPI namespace resources and firmware-mediated start methods remain separate integration gates. Host-driven MMIO does not qualify guest execution. |
| Runtime firmware services | Generic `environment/arm_smc` and `environment/uefi_rts` modules are empty. Specific PSCI calls exist elsewhere. | Do not infer general SMC/FF-A or UEFI runtime-service support from a working shutdown primitive. |

The current compile-time ACPI/DT exclusivity is a project constraint, not a
claim that firmware standards universally forbid exposing both descriptions.
Supported boot profiles and their authoritative input must be selected
explicitly. A rejected description must not trigger access through another
description or a guessed QEMU address.

## Captured Arm interrupt profile

The operational ACPI Arm path requires exactly one MADT from the boot catalog.
On the BSP, before secondary startup, an allocation-free parser checks its
44..65536-byte size, signature, complete declared length, checksum and every
entry boundary. Known GICC/GICD/MSI/GICR/ITS entries require their complete
minimum structure. Later malformed data rejects the whole profile; it cannot
leave an earlier usable prefix. Parsed metadata is copied into fixed boot-lifetime
storage; runtime users do not reparse firmware. Missing, malformed, duplicate,
unsupported and invalid-address outcomes are distinct errors that fail boot.

The current driver accepts one explicitly version-3 distributor and up to 256
GICC identities with unique UIDs and MPIDR affinities, including at least one
enabled CPU. Redistributors come from one bounded GICR range (128 KiB to 64 MiB,
in 128 KiB units), or exact per-CPU GICC addresses when no GICR exists. ACPI's
GICR precedence makes the otherwise unused GICC base fields inapplicable. All
used spans require nonzero aligned bases, checked full physical extents and no
overlap with other GIC resources. Alignment is 64 KiB for GICD/GICR/GICC frames
and 4 KiB for ITS/v2m. One optional ITS and one optional non-secure v2m frame
are supported; additional units/ranges reject instead of silently selecting one.

Each LP must match an enabled advertised MPIDR. It resolves its redistributor
through `GICR_TYPER` affinity, not an `Aff0 * stride` assumption. Discovery reads
only complete two-frame v3 resources inside the advertised span, stops at Last
or the range end, and rejects four-frame/VLPIS geometry before control writes.
Mapping failure is terminal. Validated bases are retained in fixed per-LP
storage. These Device mappings and their existing intermediate-table charges
remain owned by the kernel root for its lifetime; they are not adopted CPU data
frames or a device shutdown/recovery contract. The finite walk assumes individual
MMIO reads return and is not a physical bus latency guarantee.

MSI availability comes from captured ITS/v2m metadata. A familiar distributor
address never proves a frame exists. Missing optional MSI resources disable MSI,
including direct v2m allocation. The v2m allocator honors the firmware SPI
override flag, otherwise validates the complete MSI_TYPER fields: base at least
32, count 1..64, and exclusive end no greater than 1020. Distributor-only mapping
does not touch an absent MSI frame. No QEMU GIC/MSI address fallback remains.

## Remaining platform assumptions

The virtual timer PPI and other timer metadata still need independent validation.
The Arm GIC profile does not validate general XSDT/RSDP capture, other MADT
consumers (including x86), AML, IORT requester-to-ITS routing, or the ITS engine's
backing, completion and recovery. Hardware authentication, cache/access attributes
against the complete platform memory map and physical qualification remain open.
Supporting multiple GICR ranges/ITS units or v4 geometry needs a larger explicit
profile. SBSA and physical execution must be qualified separately from QEMU `virt`.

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
   IRQ/DMA publication or key release. The Arm GIC/MSI path now uses captured
   validated metadata; audit the remaining catalog/readers and timer fallbacks.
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
The [Arm interrupt checkpoint](../reports/audits/2026-12-29-arm-gic.md) records host
rejection coverage, native test/minimal boots and the unavailable native negative
injection mechanism; none establishes general SBSA or physical qualification.
