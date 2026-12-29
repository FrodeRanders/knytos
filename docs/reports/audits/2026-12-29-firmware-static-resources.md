# Captured PSCI and I/O APIC resources, 29 December 2026

Arm startup now captures a required FADT PSCI conduit before secondary startup;
shutdown uses that immutable selection after the existing domain/device drain
gates. x86 startup prepares the advertised singleton I/O APIC and its hardware
pin range without a default address. Its redirection adapter now preserves both
halves and installs the destination while masked. Arm, Intel and AMD regressions,
two minimal boots and Arm PSCI shutdown pass within the scopes below.

This checkpoint starts at `8f309bd3`. The
[current contract](../../reference/platform-discovery.md#captured-psci-and-x86-io-apic)
defines supported profiles. [Validation metadata](evidence/2026-12-29-firmware-static-resources/validation.json)
identifies source bytes, exact commands and public artifacts. Archived captures
have [checksums](evidence/2026-12-29-firmware-static-resources/SHA256SUMS).

These are platform boundaries that remain necessary with a full AML interpreter.
FADT supplies Arm PSCI and MADT supplies interrupt-controller descriptions;
namespace device/resource/power methods add another source of information that
must be validated before driver use. This batch adds no management protocol or
temporary namespace substitute. AML implementation remains separate work.

## Findings and correction

The former Arm poweroff path already rejected a missing PSCI conduit. It did
not guess a fallback, but reparsed FADT at shutdown using a first-match lookup
and checked only a short prefix. It now requires complete singleton selection,
supported FADT 5.1+/6 minimum layout, Hardware-reduced ACPI, PSCI compliance and
known Arm boot flags. Selection is captured on the BSP; poweroff cannot change
SMC/HVC selection through a later table read. Returned SYSTEM_OFF remains fatal.
The existing service/device quiescence requirements are unchanged.

The former x86 reader could read fields beyond short MADT entries, return a
usable prefix despite later malformed bytes, and accept the first I/O APIC.
Discovery failure selected address `0xfec00000`. Controller mapping and parsing
could occur on first runtime access beneath an enclosing device guard. GSI-to-pin
subtraction could underflow, and a mask operation read an unchecked pin before
the later write-side bounds check.

The replacement uses the shared bounded complete root/singleton reader on both
architectures. The x86 MADT parser requires one supported descriptor and checks
the whole list, aligned physical window, ID and software GSI bound. BSP hardware
preparation checks actual ID/version and pin count, then retains controller and
immutable range together. Runtime paths use that owner; unsupported GSIs reject
before vector claim or indexed access. The low-level adapter also bounds direct
pin reads/writes against the captured count. Missing, malformed, duplicate or
unsupported descriptions stop boot rather than select another address.

Tracing the actual adapter found a separate data-path defect: `read64` spliced
the upper half through a low-word mask, clearing the low half and discarding the
high half; `write64` selected a low-word mask before shifting by 32, producing
a zero high word. The corrected adapter combines/splits the full value directly.
It writes masked low, complete high destination, then final low. Read/modify/write
mask operations preserve destination, vector, polarity and trigger bits.

These are source-confirmed defects and reproduced register-model behavior, not
an exercised exploit or attribution of any historical interrupt failure. Masking
does not prove an old interrupt drained or permit physical release/vector reuse.
General routing policy and hardware lifecycle qualification remain separate.

Unused raw MADT entry overlays/indexing and the inactive unchecked FADT overlay
were removed. There were no live callers of those APIs. This removes an unused
unsafe parser surface; it is not represented as a reproduced runtime defect.
No new cleanup family or data-frame ownership is introduced. Existing root-owned
MMIO mappings and intermediate-table backing remain retained for the boot lifetime.

The static layouts are specified by
[ACPI 6.6 section 5.2](https://uefi.org/specs/ACPI/6.6/05_ACPI_Software_Programming_Model.html).
The current x86 profile accepts one controller, versions 0x11/0x20, 1..120 pins
and a full GSI interval below 256. Additional controllers and wider indexed
register/GSI profiles require explicit implementation and qualification.

## Qualification

| Check | Result and boundary |
| --- | --- |
| FADT parser | Three host tests: SMC/HVC selection, supported versions, every truncation, signature/checksum/declared-size failures, unsupported versions, PSCI/Hardware-reduced/reserved flags. |
| MADT/controller profile | Four host tests: singleton and complete list, known short-entry sizes, later malformed data, physical window, reserved/ID/GSI fields, actual ID/version/count, index capacity and nonzero GSI-base conversion. |
| Actual I/O APIC adapter with indexed-register model | Three additional tests: nonzero destination and low control survive read/mask/unmask; destination is installed between masked and final low writes; invalid pins cause no indexed access; mapping/identity failure never redirects or publishes a usable controller. The harness also registers the four parser tests above. A private control restoring the former upper-half masking fails the destination test as intended. |
| Related host checks | Eight early-directory/timer, ten GIC and nine serial tests pass. Strict pure-parser and Arm/x86 normal-profile Clippy, formatting and diff checks pass. No broad host-suite rerun or dependency advisory scan is claimed. |
| Native Arm regression | QEMU 11.2.0, four CPUs, 512 MiB, `virt,gic-version=3,msi=gicv2m`, SMMUv3, no network: 17 passed, zero failed/pending. BSP logs captured PSCI HVC. |
| Native Arm shutdown | Isolated shutdown suite passes 1/0/0, drains the production object store and two device adapters, emits POWER-OFF REQUESTED via PSCI HVC, and QEMU exits. The runner explicitly accepts verified PSCI poweroff. Generic diagnostics retain `guest-exited` / unavailable snapshot; this is intentional shutdown, not a passing generic `complete` capture. It does not qualify physical power removal. |
| Native x86 Intel/AMD | Four CPUs, 512 MiB, q35, TCG, no network, respective IOMMU: each passes the selected 15-test suite with zero failed/pending. Both identify I/O APIC ID 0, address `0xfec00000`, GSI base 0 and 24 pins. The baseline uses MSI and does not establish physical wired interrupt delivery to a nonzero destination; the register model supplies that functional check. |
| Native minimal Arm/x86 | Four CPUs, no regression fixtures: both reach BOOT COMPLETE, local storage ready and services submitted. This qualifies mandatory preparation independently of self-tests. |
| Build/manual | All native kernels pass assembly-permission checks. Arm bundled services use the required build script in the selected mode. Two LaTeX passes produce the updated 286-page PDF. |

Kernel SHA-256 identities:

- Arm regression: `6c9b49bfc1f377512e1fad40c63cde669bfda0976072021cacd220651afa963c`.
- Arm shutdown: `9d13062d2903cb6ab9b68fc8c7a62285d13744cc31ec1ece468f3ceeb01c17e6`.
- Intel/AMD regression: `f8f90dcfef4b911cc602255c3b02c7356987bffc50f1611bbd9cd279f9e80810`.
- Arm minimal: `81e0f676a5f121d6145697e12c584fe1401e9bcb5030a3a701ce17431039b7f0`.
- x86 minimal: `0a0badbb599b4151af59a715db865028d54ecab2669fb08b432ca29e33b58120`.

All use public development trust. Guest bounds were chosen before each run:
180 seconds for regressions/shutdown, 120 seconds for minimal boots. The exact
commands and input identities are retained in validation metadata/manifests.

## Limits and separate diagnostics

The first x86 Clippy preflight rejected an Arm-only `SdtHeader` import after
removing the legacy reader. Its original diagnostic is preserved separately;
the import is now target-qualified. Intermediate uncommitted source snapshots
are unavailable, so that log does not qualify the final source.

No native malformed-table, unexpected controller identity/version/count, mapping
failure or alternate SMC platform is injected here. The earlier Arm `-acpitable`
injection limitation remains; host controls are not native rejection evidence.
SBSA firmware is absent, physical platforms and VMware are not requalified, and
production trust remains disabled. General catalog/backing/alias validation,
PCI `_PRT` / ISA interrupt overrides / routing policy, interrupt drain and vector
reuse, general AML power methods, and native Arm TPM custody remain open.
The earlier optional trace strict-Clippy blocker is unchanged and remains in the
security incident register; this batch does not rerun or close it.

Next work is to consolidate the remaining catalog/backing boundary and define
the required AML namespace/resource subset against the existing typed driver
contracts. A namespace implementation cannot replace those validation and
ownership contracts.
