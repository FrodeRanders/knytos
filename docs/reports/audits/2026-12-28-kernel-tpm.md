# Kernel TPM state and block placement, 28 December 2026

The public x86 `boot_handoff_test` kernel now independently verifies locked TPM
installation state over native CRB before selecting artifact authority. It
requires the delivered record to equal a stable TPM snapshot and retains the
complete transport/fence/snapshot through prepared and published trust. The
compiled public recipient remains a fixture; this implements no protected
kernel key release. SEC-04 remains partial and production disabled.

This batch starts at `86f1537f`. The
[current contract](../../reference/boot-installation.md#native-tpm-transport-profiles)
defines discovery, page bounds, polling and terminal ownership. Evidence lives
under [this checkpoint](evidence/2026-12-28-kernel-tpm), with failed captures kept
separate from passing repeats. The validation summary records routine checks.

## Native boundary

One checksum-valid ACPI TPM2 client descriptor supplies the direct CRB control
area. The adapter rejects other start methods before MMIO; it uses no fixed
physical-address fallback. Both advertised buffers must lie wholly inside one
owned 4 KiB mapping above the register area. The engine submits each command
once, validates completion/profile/framing, and erases used device buffers before
returning a successful response. It never follows an external buffer pointer.

The kernel address space owns a fresh supervisor/NX/uncached alias and any
original intermediate-table charges for kernel lifetime. BSP polling runs before
AP/service startup, after the address-space guard leaves, preserving masked IRQs.
There is no installed early TPM IRQ/readiness producer. Locality acquisition and
each complete command have one absolute two-second TSC deadline plus a
20-million-observation ceiling for a stalled clock. This is a bounded terminal
fixture policy, not event-driven readiness or physical TPM latency qualification.
An uncertain owner retains locality, engine, mapping and backing without reset,
cancel, in-flight wiping, unmap, refund or command replay. Failed live engines
reject later calls without I/O; failed claim owners expose no extraction API.

`PendingFence::adopt_locked` verifies the exact locked public attributes and
Names of all three participating NV indices, without reissuing guard lock
commands. The counter/slots/counter snapshot selects one complete installed
record. Only that record enters installed-state verification; a module is a
comparison input. The prepared trust retains the hardware owner, recipient,
complete installation identity and erasing management profile. Held-profile
publication rejection preserves that same graph. Successful publication moves
the TPM owner into kernel-lifetime installed trust.

## Preserved initial failure

The [first native campaign](evidence/2026-12-28-kernel-tpm/initial-ecam-failure/results.json)
failed its positive case. Its kernel SHA-256 was
`0390b75fa32986d2011e42909d9b017c4cceaf781667c86348381be4358eb99a`.
The [serial capture](evidence/2026-12-28-kernel-tpm/initial-ecam-failure/guest/handoff-present.serial.log)
records these distinct observations:

```text
[+     0.027921] [boot handoff fixture] TPM locked snapshot counter=2 PCR-update=136
[+     0.527439] [boot handoff fixture] selected installed revision=1 policy=7 management=true
[+     0.527876] [boot trust] artifact authority selected before platform services
Kernel panic:
panicked at crates/catten/src/device_management/drivers/busses/pci_express/ecam/mod.rs:52:45:
Failed to map large page for a PCIe ECAM!: AlreadyMapped
```

The new small TPM alias occupied a page-table subtree in the same virtual arena
used later for ECAM. Large-page discovery tested for a large leaf only. A present
smaller-page table therefore looked free, although block mapping correctly
rejected its occupied descriptor slot. AArch64's equivalent discovery had the
same leaf-versus-slot error. Both architectures now query descriptor occupancy,
including live smaller mappings, retained empty tables and enclosing blocks.
Discovery neither promotes nor tears down tables.

A shared private-root regression places a small leaf away from a block base,
checks both large and huge placement/range exhaustion, unmaps it, then repeats
against the retained empty subtree. It verifies unchanged table charges and
active roots, then exact private backing recovery. The corrected native
composition retains its early small TPM alias and proceeds through ECAM and
policy publication. The failed run is not attributed to TPM latency or erased
by the passing repeat. The original complete uncommitted source snapshot was
not archived; its manifest retains per-file identities and diagnostics.

## Qualification and limits

The [final campaign](evidence/2026-12-28-kernel-tpm/qualified/results.json) passes
all twelve cases with a fixed 180-second deadline per guest and confirmed
fixture/container disposal. Its kernel SHA-256 is
`0158ede0841737114e42b142067227b84fffa987869721bf9a48f21bb9b2a94f`.
Both final source manifests match the committed source bytes. The
[case verdicts](evidence/2026-12-28-kernel-tpm/qualified/guest/campaign.json)
and serial logs distinguish the following controls:

| Controls | Required result |
| --- | --- |
| Management present / absent | Guard selection, native locked snapshot, exact complete selection, artifact authority, resource consumption and policy publication in order, followed by installation-identity controls. Present management also requires held-profile rejection with the same profile/TPM owner preserved. |
| Missing record, duplicate configuration, unknown module, wrong record size | Exact grammar rejection before authority. |
| Missing management, corrupt resource signature, wrong policy context | Exact selection or management-authentication rejection before authority. |
| Unlocked NV profile | `TPM locked state rejected: InvalidNvIndex`; no acquisition replay or module fallback. |
| TIS interface supplied to the CRB fixture | `TPM descriptor rejected: Profile`, before MMIO or authority. This is not TIS support. |
| Correctly sized ordinary module as installed record | A 512-byte captured configuration module passes size admission, then rejects `TPM installation mismatch` against the real locked snapshot. |

The final present-management capture reports native snapshot at 0.026777
seconds, complete selection at 0.351462, the block-placement regression at
1.348630, held-profile rejection at 14.893490, management consumption at
14.893608, policy publication at 14.893880 and deferred installation-identity
controls at 17.176330. Negative cases cannot pass after any artifact selection
or policy publication, and unrelated panics/timeouts never qualify.

OVMF code SHA-256 is
`1a46295574430cfb7f825ee3e4dc64b052acbef08e310377ed7c64cb757a9dc1`;
the container identity is
`sha256:5a9a55726538fbf8a0944475c1f05308a6b3c9c3c704ea1f2939b0872494af91`.
The final package capture identifies QEMU 10.0.13, OVMF 2025.02, swtpm 0.7.1,
libtpms 0.9.2 and tpm2-tools 5.7. The
[validation summary](evidence/2026-12-28-kernel-tpm/validation.json) records
126 passing launch host checks, including compile-fail checks, with one real-NV
test separately ignored; twelve focused CRB/fence tests; seventeen Python
verifier/image-policy checks; strict launch Clippy; formatting; native assembly
permission checks; and the two-pass, 286-page manual build. No source dependency
versions change. The [checksums](evidence/2026-12-28-kernel-tpm/SHA256SUMS)
cover the archived evidence.

The separate [eleven-case repeat](evidence/2026-12-28-kernel-tpm/preliminary-eleven/results.json)
passed before adding the explicit correctly sized module-versus-TPM mismatch
control. Its manifests identify intermediate source files, including test-only
Clippy adjustments made afterward; it is not substituted for final evidence.

The [Arm paging run](evidence/2026-12-28-kernel-tpm/aarch64-paging/serial.log)
uses four CPUs, a fresh instance disk and a preselected 180-second deadline.
Kernel SHA-256 is
`147bae142b423714a8124364734e43c6a44e3dd8411d615dde9c6868e02948db`.
It reports the new block-placement control at 1.230116 seconds and
`SELFTEST COMPLETE: passed=17 failed=0 pending=0` at 15.455630 seconds.
The [artifact manifest](evidence/2026-12-28-kernel-tpm/aarch64-paging/artifacts.json)
records the kernel/symbol identities; those large binaries are not included.
This run has no TPM attached and qualifies no Arm TPM behavior.

The register model covers descriptor bounds/checksum/class/start method,
page-contained buffers, successful erasure/output, immutable profile checks,
malformed responses, absolute deadlines, clock regression, in-flight timeout,
blocked replay and inert abandonment. Locked-state adoption tests verify that
only public reads occur and any unlocked definition rejects with the transport
retained. A preliminary model initially auto-completed a preset busy register;
its busy control was corrected. Strict Clippy initially flagged explicit drops
of inert `ManuallyDrop` owners and a test slice reference; the deliberate
abandonment checks now have scoped rationale and the slice expression is fixed.

Known x86 UEFI dependency future-incompatibility warnings and earlier TPM-tool
crashes remain separate open limitations. Dependency versions do not change;
this batch claims no new advisory scan. Fresh software TPM state, public
fixture roots/authorization and host-controlled firmware supply no production
rollback protection or custody. Secret files and private TPM emulator state
are excluded from evidence; disposal is not physical-erasure qualification.

FIFO is required for QEMU Arm `virt`; CRB remains a required target on x86 and
Arm platforms advertising it. Arm SBSA does not imply universal direct CRB:
firmware discovery, MMIO/cache/barriers, monotonic clocks and start methods need
separate implementation and execution qualification. The current kernel
adapter is x86 direct CRB only.

Limine's measured configuration enables configuration/kernel PCRs 8/9.
Measurements require approved expectations at the actual kernel-side release
phase; the existing recipient fixture uses separately enrolled PCRs 4/7 plus
complete installed state. Production should retain ciphertext on NVMe and bind
node-local secret release/key operations to its enrolled TPM, approved complete
boot/installation state and rollback policy. A released key still needs owned
RAM lifetime and erasure. Authenticated entry order/verifier revision,
TPM/channel identity, privileged-writer/hierarchy/reset exclusion, recovery,
protected kernel key consumption, AArch64 TPM execution and physical-platform
qualification remain open. No production finding is closed by this checkpoint.
