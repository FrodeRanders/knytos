# Immutable ACPI catalog, 30 December 2026

Every operational ACPI consumer now borrows one bounded kernel-owned snapshot.
Before the heap and early Arm console, capture validates source backing, copies
and checks the complete XSDT directory, and includes the FADT-linked DSDT and
ordered SSDTs. There is no second early/runtime catalog or live firmware-table
lookup. All six native boot/shutdown profiles and twelve TPM handoff cases pass.
AML evaluation remains unimplemented; its required integration contract is now
[documented](../../reference/acpi-namespace.md).

This checkpoint starts at `7fc7e1a2`. Work began on 29 December and completed on
30 December, Europe/Stockholm. [Validation metadata](evidence/2026-12-30-acpi-catalog/validation.json)
records commands, source identities and artifact identities; preserved captures
have [checksums](evidence/2026-12-30-acpi-catalog/SHA256SUMS). The living
[platform contract](../../reference/platform-discovery.md#captured-firmware-catalog)
defines the supported profile and remaining gates.

## Findings and correction

The former catalog published physical table addresses. Consumers independently
created slices and reparsed the source, including runtime DMAR requester checks.
The early console/timer singleton walker was separate from the heap-backed
catalog. Table length, checksum and physical-mask checks did not establish that
the entire source span had mapped, non-allocatable firmware backing. This was a
source-confirmed validation/lifetime gap; no exploit or historical failure is
attributed to it here.

One non-retryable BSP initializer now captures trusted Limine revision-6 map
metadata into fixed storage. Every source header/body read first requires the
complete physical span inside allowed mapped firmware regions, rejects gaps or
forbidden overlaps, and checks HHDM arithmetic. Sources cannot overlap the
kernel arena or usable-frame allocator storage. Discovery addresses still come
from the RSDP request and ACPI pointers; map classification supplies no alternate
address or device authority.

Capture checks both RSDP checksums, complete XSDT geometry, every referenced
SDT's declared size/checksum, source disjointness and header agreement across
the copy. Later malformed data cannot publish an earlier usable prefix. It
requires a supported unique FADT and exactly one linked DSDT, preserving SSDT
order. The explicit limits are 1024 map regions, 256 root entries, 64 KiB per
SDT, 258 table metadata entries and a 1 MiB aggregate arena including alignment.
Failure retains the private arena and terminal error without reset or retry.
All consumers, including MCFG, IORT, DMAR, IVRS and TPM2, use captured bytes.

The full arena, 24 KiB map storage and fixed metadata remain kernel-image
backing even when only a few KiB of tables are used. No runtime admission ceiling
is increased and no data frame or new cleanup family is introduced. Existing
kernel-root MMIO/table owners remain unchanged. The arena is immutable through
the Rust API; its pages have not gained a separate read-only mapping guarantee.

The AML contract specifies device identity/resources and PCI routing results,
complete resource parsing, operation-region authority, execution/allocation
budgets, accepted-work ownership and cancellation/no-replay behavior. It also
requires resolving the bootstrap cycle: AML needed to discover a TPM before key
release cannot reside only in an encrypted service unlocked by that TPM. No
interpreter dependency or placement has been selected, and copying DSDT/SSDT
bytes grants no permission to execute firmware code.

## Qualification

| Check | Result and boundary |
| --- | --- |
| Catalog and backing | Eleven host tests, including three common root/table tests. They cover source mutation/disposal after capture, ordered SSDTs, linked DSDT, duplicate/overlap and late errors, header changes, truncated/oversized tables, aggregate capacity, 256/257 directory boundary, partial-copy failure, backing holes/adjacency/forbidden overlap, mask/overflow and region capacity. Allocation tracing observes zero heap allocations through backing capture, table copy and lookup. |
| Related host checks | Four timer, nine console, ten GIC, three FADT, four I/O APIC parser and three actual adapter-model checks pass. The model also repeats the four parser tests and rejects the former upper-half masking control. Eleven bootstrap-storage tests plus three rejecting allocation/calibration controls pass. Ten guard-result and three handoff-result tests pass. Root tests repeated by the timer harness are not additional unique coverage. |
| Native Arm regression | QEMU 11.2.0, four CPUs, 512 MiB, `virt`, SMMUv3, no network: 17 passed, zero failed/pending. Catalog: 10 tables, 6945 immutable bytes. |
| Native Intel/AMD regression | QEMU 11.2.0, four CPUs, 512 MiB, q35, respective IOMMU, no network: 15 passed each, zero failed/pending. Catalogs: nine tables, 9574/9655 immutable bytes respectively. |
| Native Arm shutdown | Isolated suite passes 1/0/0, drains the object store and two device adapters, requests PSCI HVC poweroff and exits QEMU. The runner verifies shutdown; generic diagnostics intentionally retain `guest-exited` / unavailable snapshot. |
| Minimal Arm/x86 | Both reach `BOOT COMPLETE`, local storage ready and services submitted without regression fixtures. Catalog counts/bytes match their corresponding regression profile. |
| Native TPM handoff | Twelve public enrolled x86 guard/TPM/captured-volume cases pass, including present/absent management resource, module/record rejection, management signature/policy rejection, unlocked TPM state, unsupported interface and record mismatch. Container QEMU 10.0.13, OVMF 2025.02, swtpm 0.7.1, libtpms 0.9.2; firmware/image identities are archived. This exercises captured TPM2 discovery and existing native locked-state verification, not production custody. |
| Build and documentation | Strict normal-profile Arm/x86 kernel Clippy, workspace formatting and diff checks pass. Native runners verify assembly permissions. Required Arm service builds run through the bundled-service script. The updated manual builds to 287 pages with cross-reference passes. |

Kernel SHA-256 identities:

- Arm regression: `ad3a8f02983913e1fee3c625b5ce81356c0a5960881b4a655b153dcf953bebd9`.
- Intel/AMD regression: `09b4107ad79cbd69c000e7e3f98917148feb629458314b80ff6cc1f884d54a71`.
- Arm shutdown: `a77d471c3d8135078ae5270232de89a309b35a08adbc81b57f146c4315f6d297`.
- Arm minimal: `e39682b01bdea97f85f3781547a85b973fcc00037029970ca74d1ee575487eba`.
- x86 minimal: `e3a37164bac332f6e8c46398b5aedf65c5ad8d69b434c430ccbd33f34938c06c`.
- TPM handoff: `611bd7a63de6701157d39e34b027dfa6b00c4d3f12c67af90e9ded92d81eecdc`.

Guest bounds were selected before runs: 180 seconds for regressions, shutdown
and each handoff case; 120 seconds for minimal boots. All use development trust.

## Limits and separate diagnostics

The first host harness preflight failed because its private module made an
unused public error variant a denied dead-code warning. Exporting the harness
module corrected that boundary. The first Arm strict Clippy preflight rejected
a collapsible nested conditional; the code was corrected without a suppression.
Original diagnostics are preserved separately. Intermediate source snapshots
are unavailable, so those logs do not qualify final source. After executable
edits, later Rust changes were documentation and additional `cfg(test)` coverage;
final handoff metadata hashes all 650 source/build inputs and matches this tree.
Earlier boot manifests retain their original dirty-tree/artifact identities.

No native malformed-source/backing injection, hostile firmware writer or bus
fault is exercised here. Host negative cases are not native rejection evidence;
early Arm catalog rejection may also prevent SPCR output. Firmware/bootloader
trust, independent DMA writer exclusion during copy, hardware authentication,
remaining SDT body/parser policies, PCI/ISA routing and FACS/global-lock semantics
remain separate gates. SBSA firmware remains unavailable; physical and VMware
execution are not renewed. AML, operational DT, native Arm TPM and production
custody remain open. Prior intermittent incidents and the optional trace-profile
strict-Clippy blocker remain unresolved; successful baseline boots do not close
them.
