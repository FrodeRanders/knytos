# Arm timer and console resources, 29 December 2026

Arm startup now requires a captured GTDT virtual-timer description and valid
counter frequency. The early console and UART fixture use captured SPCR resources
without QEMU address/IRQ defaults. Four-core native QEMU passes all 17 registered
tests and a minimal boot. Host controls exercise rejected metadata and console
initialization without replay. Optional `scheduler_trace` strict Clippy remains
blocked by a separately preserved diagnostic in unchanged trace constructors.

This checkpoint starts at `28dc7348`. The
[current contract](../../reference/platform-discovery.md#captured-arm-timer-and-console)
defines supported profiles and limits. [Validation metadata](evidence/2026-12-29-arm-boot-resources/validation.json)
identifies source bytes, exact commands and public artifacts. Archived logs and
manifests are covered by [checksums](evidence/2026-12-29-arm-boot-resources/SHA256SUMS).
No historical evidence is replaced by these passing runs.

## Findings and correction

The former timer path did not consume GTDT. It always enabled/dispatched PPI 27,
retained that constant in timer metadata, and accepted a dispatch-number setter
without changing hardware wiring. Counter-period arithmetic used an unchecked
firmware frequency, including possible division by zero. No per-LP consistency
check preceded timer readiness. GIC wake/RWP failure logged and continued.

The console's missing-SPCR route selected a fixed QEMU PL011 address. Its reader
used first-match XSDT lookup and could treat malformed-root lookup failure as
absence. PL011 spacing, full physical mapping extent and controller/IRQ metadata
were not preserved together. The UART fixture independently substituted IRQ 33
and a default base; restart recomputed that interrupt identifier.

These are source-confirmed missing validation and fallback policies. No exploit,
production deployment, physical fault injection or cause of an older timer
incident is asserted.

The new pure early-directory parser validates the complete bounded ACPI 2+
RSDP/XSDT and each referenced SDT, scans through later entries and rejects a
duplicate requested signature. Its reader bounds physical extents before forming
complete slices. It does not initialize a heap-backed catalog or log recursively.
SPCR and GTDT copy their selected metadata into boot-lifetime state. Trusted
mapped immutable firmware backing remains a platform prerequisite; validating
bytes does not authenticate physical pointers or alias permissions.

GTDT revisions 2/3 supply a level PPI, full-width INTID, polarity and Always-on
metadata. Controller configuration, dispatch and timer state share that INTID.
The GIC sets/checks level configuration while disabled and stops boot on bounded
wake/RWP rejection. CNTFRQ must be nonzero and fit its 32-bit field; each LP checks
the BSP rate before Ready. A dispatch-number change rejects unless it matches
the captured wiring. Invalid early rates disable timestamp decoration while
mandatory timer setup still rejects them. Existing period quantization is
unchanged; no accuracy, drift, counter-progress or cross-LP phase proof is claimed.

SPCR validates register family/spacing/access, a complete page-rounded span and
an optional GIC SPI. Console mapping requests only the implemented register
footprint. Absent/rejected/unmappable selection disables the sink and cannot
replay initialization. The PL011 fixture requires the captured page-aligned
resource and IRQ and retains both across restart; no default remains. Existing
kernel-root mapping ownership and charges persist for their actual lifetime.
This adds no physical release/reset/recovery authority or new cleanup family.

The GTDT field/flag contract is defined by
[ACPI 6.6 section 5.2.24](https://uefi.org/specs/ACPI/6.6/05_ACPI_Software_Programming_Model.html).
The current profile intentionally supports a bounded subset; memory-mapped
platform-timer entries have their outer array bounded but are never activated.

## Qualification

| Check | Result and boundary |
| --- | --- |
| Early directory | Four host tests: RSDP identity and both checksums; complete XSDT/SDT sizes, capacity, physical spans, missing/duplicate selection, invalid later table and every short header. |
| Timer profile | Four host tests: all PPI values 16..31, supported level flags and revisions, malformed/truncated/checksum/unsupported data, complete ignored outer arrays, rejected retargeting and counter-rate bounds. These call the production pure parser; they do not simulate system-register writes. |
| Serial | Nine host tests: family/access/spacing, mapped extent, IRQ class/range, exact table, register I/O and data readiness, bounded transmitter failure, missing selection, mapping rejection and one-shot publication without replay. Host mapping adapters do not qualify physical MMIO or root aliases. |
| Related host checks | Ten GIC tests; eleven bootstrap-storage tests plus three rejecting controls; ten boot-profile and five boot-result tests pass. No broad host-workspace rerun or dependency advisory scan is claimed. |
| Strict normal checks | Host parser Clippy and Arm `acpi,kernel_tests` / x86 `acpi` Clippy with denied warnings pass. Formatting passes. The optional trace compiler check passes; its strict Clippy failure is separate below. |
| Native Arm tests | QEMU 11.2.0, four CPUs, 512 MiB, `virt,gic-version=3,msi=gicv2m`, SMMUv3, no network: 17 passed, zero failed/pending. Log captures GTDT PPI 27, active-high, Always-on false, frequency 62,500,000 Hz, all four redistributors and complete UART restart/interrupt authority checks. |
| Native Arm minimal | Same machine class and four CPUs, without regression fixtures: `BOOT COMPLETE`, local storage ready and services submitted. This qualifies mandatory preparation independently of self-tests. |
| Build inputs/manual | Both native kernels pass assembly-permission checks. The runners build bundled services through `scripts/build-knytos-services.sh` in the selected mode. Two LaTeX passes produce the updated 286-page manual. |

Test kernel SHA-256:
`4d874981d3637c8aa48798672a9b39640c7e88635e240f1298eb42506c1741e9`.
Minimal kernel SHA-256:
`ce3d5ba810b32a713da32c90a6bffa024dfd41d8552ff5aca347e38ff3ffc65f`.
Both use public development trust. Guest observation bounds were selected as
180 seconds for tests and 120 seconds for minimal boot before execution.

## Separate failures and remaining gates

The initial Arm Clippy preflight found stale UART helper references and an
uncaptured restart IRQ (`E0425`). The fixture now retains its original IRQ with
its base. The following preflight rejected `chunks_exact` under the pinned
Clippy policy; the directory loop now uses fixed arrays through `as_chunks`.
Original logs are archived separately. Intermediate source snapshots are not
available; those logs do not qualify the final source.

An extra `acpi,kernel_tests,scheduler_trace` strict Clippy invocation fails in
unchanged `debug_trace.rs` at `DebugTrace::new` and `ThreadLifecycleTrace::new`.
It estimates 1,835,024 and 1,703,952 bytes, above the 512,000-byte threshold.
Those functions feed static initializers. No runtime stack allocation/overflow
was observed, and no causal attribution to this patch is established. The exact
file identity equals the parent revision. A separate trace compiler check passes;
this does not close the lint or qualify native trace execution. Review constant
initialization and its context before accepting that optional profile. The
[security incident register](../../reference/security-remediation.md#unresolved-incidents)
keeps this blocker visible.

Malformed firmware, alternate physical PPIs, clock-rate mismatch and GIC wake/RWP
failure are not injected into a native guest in this checkpoint. The earlier
Arm `-acpitable` injection mechanism remains unavailable; host negatives must not
be represented as native rejection. SBSA firmware is absent and no physical
hardware is qualified. General catalog/backing validation, FADT/PSCI fallback,
x86 MADT readers, deep power states and native Arm TPM integration remain open.
Production trust remains disabled. Next work is the remaining required-resource
readers and their fallback/error policies; optional trace initialization needs
its own qualification boundary.
