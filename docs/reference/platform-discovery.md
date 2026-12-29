# Platform discovery boundaries

Incomplete AML and device-tree support is a general platform limitation. TPM
integration exposes it; it does not create it. Current operational boots use
ACPI table readers and a limited set of qualified machine profiles. A successful
boot or a TPM transport test does not establish general Arm/server discovery.

AML namespace evaluation adds device identification, resource methods and power
methods. Static FADT/MADT parsing and validation remain required with an AML
interpreter: they supply Arm PSCI and interrupt-controller descriptions used by
the kernel. Captured resource bounds and driver ownership also remain required
when a future namespace method supplies a resource. These are shared platform
boundaries, independent of management protocols.

## Current coverage

| Surface | Implemented boundary | Remaining limitation |
| --- | --- | --- |
| Limine and ACPI catalog | Boot responses, XSDT catalog and subsystem-specific SDT readers. PCIe uses MCFG; Arm startup uses readers for interrupt, serial, timer, PSCI and IOMMU information. GIC and early timer/console use the bounded profiles below. | General catalog/backing validation, remaining readers, required/optional distinctions and every caller's fallback policy require explicit qualification. |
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

## Captured Arm timer and console

Early SPCR selection and mandatory GTDT preparation share an allocation-free
singleton lookup. Its current profile accepts the 36-byte ACPI 2+ RSDP, checks
both RSDP checksums and the signature/revision/length, and validates a complete
checksum-valid XSDT with at most 256 entries. Every referenced SDT has a complete
36..65536-byte header/length/checksum and a checked full physical extent. The
whole directory is scanned: a later duplicate requested signature or malformed
table rejects selection rather than returning an earlier usable prefix. No
logging or heap-backed catalog initialization occurs during that walk. The
firmware reader still relies on retained mapped immutable backing; these checks
do not authenticate arbitrary physical pointers or their HHDM aliases. Other
catalog/readers have not all migrated to this boundary.

The BSP requires one GTDT before preparing timer slots or starting APs. Revisions
2/3 supply the EL1 virtual system-register timer, with a full-width GSIV in
16..31 and only known level-triggered flags. Polarity and Always-on are retained;
GIC polarity is platform wiring, not a programmable ICFGR field. The GIC sets and
checks level configuration while the source is disabled. Wake/RWP failures stop
boot under the existing million-observation bound, without enabling CPU IRQs,
reset or retry. PPI enablement, dispatch and timer metadata use this captured
INTID; no constant PPI-27 fallback remains. Changing the timer's dispatch number
rejects unless it equals that immutable description.

CNTFRQ_EL0 must contain a nonzero 32-bit frequency. Period conversion cannot
divide by zero or produce a zero period. Each LP must report the BSP's captured
frequency before its timer slot becomes Ready. Invalid early rates disable
timestamp decoration; mandatory timer preparation still rejects them. This is
configuration validation, not a counter-progress, cross-LP synchronization,
precision/drift or authenticated security-time proof. Deep power states and
Always-on guarantees need separate qualification. GTDT memory-mapped timer records
are ignored after bounding their outer array; their internal frame resources and
watchdogs are not activated or qualified.

The serial console captures one optional SPCR before heap startup. PL011/SBSA
word access requires 32-bit spacing and word/default access; byte-MMIO 16550
requires 8-bit spacing and byte/default access. SystemMemory, zero bit offset,
nonzero aligned address, exact bounded table and the complete page-rounded
register window are checked. The mapping request covers only the implemented
register footprint (72 bytes for PL011, eight for 16550), not an extra page from
an unaligned base. No UART initialization/power/reset programming is attempted.

SPCR may omit an IRQ for polling. An advertised interrupt must be a GIC SPI
32..1019 with no legacy IRQ or mixed controller flags. The EL0 PL011 fixture
requires that captured IRQ and page-aligned resource, retains both through
restart, and never substitutes IRQ 33. Absent, duplicate, malformed, unsupported
or unmappable consoles remain disabled without guessed addresses. Initialization
is attempted once; failed selection/mapping or a later transmitter failure does
not replay it. Missing serial output is not boot-completion evidence; a platform
without an accepted serial console needs another qualified diagnostic sink.

## Captured PSCI and x86 I/O APIC

Arm BSP preparation requires one complete FADT selected through the bounded
singleton reader. The supported subset is FADT 5.1+ or version 6 with its complete
minimum structure, Hardware-reduced ACPI and PSCI-compliant flags, and no unknown
Arm boot flags. Its SMC/HVC selection is copied once. Shutdown borrows that
captured selection after the existing domain/device quiescence gates; it never
rereads firmware or guesses another conduit. A returned SYSTEM_OFF remains fatal.
This does not implement general AML power methods or x86 `_S5` poweroff.

The x86 BSP uses the same bounded singleton reader for one complete MADT. The
current profile requires one exact 12-byte I/O APIC descriptor, a nonzero aligned
4 KiB register window within the physical mask, an ID in 0..15 and GSI base below
256. The whole entry list is bounded, including later malformed records; extra
controllers reject instead of first-wins selection. No `0xfec00000` fallback or
raw-entry overlay iterator remains. Other entries have bounded outer records
and known x86 minimum sizes; their routing semantics are not implemented here.

Before AP startup, the adapter maps the advertised controller through the
kernel-root MMIO path and checks its actual ID, version (0x11/0x20) and redirection
count. It accepts 1..120 pins whose full GSI interval fits the 256-GSI namespace;
120 is the limit imposed by the 8-bit indexed register window. The immutable pin
range and controller are retained together for the kernel lifetime. Runtime
access cannot lazily initialize or reparse firmware under a device guard. Invalid
GSIs reject before vector claim/indexed access, and direct pin accesses check the
captured count before reading or writing any redirection register.

The adapter preserves all 64 bits of a redirection entry across read/modify/write.
It writes a masked low word, then the complete high destination word, then the
final low word. Mask/unmask retains destination, vector, polarity and trigger
fields. This ordering is not proof of device drain, interrupt delivery completion
or safe vector reuse. Existing kernel-root mapping/table charges remain retained;
no MMIO address is adopted as a CPU data-frame owner or a shutdown receipt.

## Remaining platform assumptions

The captured profiles do not validate general firmware backing/capture, AML,
general PCI/ISA routing (`_PRT`, interrupt overrides, polarity/trigger policy),
IORT requester-to-ITS routing, or the ITS engine's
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
   validated metadata; the virtual timer and optional serial console also reject
   invalid descriptions without defaults. Audit the remaining catalog/readers,
   including catalog/backing and general PCI/ISA interrupt routing. PSCI/FADT
   and the supported singleton x86 I/O APIC profile now use captured validation.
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
