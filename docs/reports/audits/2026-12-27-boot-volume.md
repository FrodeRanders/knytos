# Captured boot volume qualification, 27 December 2026

The UEFI guard now gives its child a memory-backed FAT16 volume built from the
exact selected buffers. The consuming sentinel reads every file from that
device and verifies the installed record, policy and artifact hashes. A separate
Limine compatibility control enters a development Knytos kernel through the
same device mechanism. SEC-04 remains partial. Production trust stays disabled.

This batch starts at `ff661e92`. The [evidence manifest](evidence/2026-12-27-boot-volume/qualification.json)
identifies qualified and preliminary captures. The [final result](evidence/2026-12-27-boot-volume/qualified/results.json)
records source hashes, image and firmware identities, signed artifact hashes
and case results. [Checksums](evidence/2026-12-27-boot-volume/SHA256SUMS) cover
all retained evidence. [Validation](evidence/2026-12-27-boot-volume/validation.json)
records host, target and documentation checks. The current [boot contract](../../reference/boot-installation.md#native-read-only-uefi-guard)
defines the delivery and ownership boundary.

## Qualified behavior

The fixed 128 MiB volume contains the selected loader, configuration, kernel,
installed record, policy and optional management input. The builder admits
lengths and cluster count before allocation and holds the original selection
borrow through use. The child device path names the registered RAM disk rather
than the physical source volume. File attributes are read-only; the trusted
firmware's block interface remains writable.

The sentinel checks that device identity, opens each file through its own image
filesystem, validates record/policy and compares all delivered artifact hashes.
Both management presence states pass. A returning sentinel also qualifies the
application-exit and snapshot-retirement path. The unsigned-child control
requires snapshot retirement after firmware refuses the executable.

The final campaign covers 19 cases with a fixed 60-second deadline per guest.
It retains the original 16 reader/selection/Secure Boot controls and adds absent
management, a returning child and Limine device compatibility. Snapshot success
requires these ordered lines.

```text
KNYTOS_BOOT_GUARD public-fixture
KNYTOS_BOOT_GUARD selected policy=7
KNYTOS_BOOT_SENTINEL snapshot verified
KNYTOS_BOOT_SENTINEL entered
```

The returning-child result requires verification and return, then confirmed
snapshot retirement before the guard's `Returned` rejection and terminal marker.
Unknown cleanup status, a surviving device, wrong TPM code, partial output,
unrelated panic or child entry in a negative case cannot qualify a result.

Both UEFI targets build and pass strict Clippy. Four boot-volume/image host
tests cover geometry/length admission, FAT copies and cluster chains, long-name
encoding, exact file bytes, optional input and EFI application classification.
Seven result-classifier tests cover evidence ordering and rejection controls.
The launch suite passes 105 checks, including its two compile-fail ownership
examples; its separately provisioned TPM test remains explicitly ignored in
that ordinary command. Host library Clippy, formatting and workflow-input
controls pass. The manual builds in two passes.

The lockfile is unchanged from the [210-package advisory qualification](evidence/2026-12-27-boot-guard/dependency-advisories.json).
No new dependency scan or advisory closure is claimed. The previously recorded
x86 UEFI SSE future-compatibility diagnostics remain unresolved.

## Limine compatibility boundary

The pinned signed Limine image reads the captured configuration and executes
its hash-bound `KERNEL.ELF`. The physical source volume has no file at that root
path. The result requires guard selection followed by Knytos's boot-mode marker;
it rejects any panic present in the capture. The worker terminates the VM after
that observation. It does not qualify subsequent service startup or a full
kernel regression suite.

The supplied kernel is an existing development release ELF, identified by hash.
This batch does not rebuild or qualify that kernel's complete source closure.
It continues to select compiled development trust. It does not consume the
captured installed record for authority or the management file for credential
preparation. Kernel consumption of those inputs is the next explicit trust
publication boundary. No recipient acquisition or custody is implemented.

## Firmware lifecycle and separate failures

[UEFI application exit](https://uefi.org/specs/UEFI/2.10_A/04_EFI_System_Table.html)
unloads the application. The guard now restricts the image class and observes
the exact loaded handle after `StartImage`, unloading only when an image is
still present. An uncertain result retains the child, disk and boot fence in a
terminal frame. Snapshot cleanup disconnects filesystem drivers, unregisters
once and independently checks device absence before releasing backing.
The [RAM Disk ABI](https://raw.githubusercontent.com/tianocore/edk2/master/MdePkg/Include/Protocol/RamDisk.h)
assigns backing ownership to its consumer. The inspected [EDK2 implementation](https://raw.githubusercontent.com/tianocore/edk2/master/MdeModulePkg/Universal/Disk/RamDiskDxe/RamDiskProtocol.c)
automatically connects during registration and ignores an uninstall status
during unregister. Those observations motivated readiness recheck and explicit
detachment/postconditions. They do not qualify arbitrary physical firmware.

Separate preliminary captures retain these outcomes.

| Capture | Observation and disposition |
| --- | --- |
| `initial-connect` | Registration succeeded, but the second controller connection returned `NOT_FOUND`. The guard rejected. Filesystem readiness is now checked against the exact registered path. |
| `exclusive-protocols` | Sentinel returned `ACCESS_DENIED` while retaining exclusive loaded-image/device-path opens across a helper that reopened them. Scoped borrows now end first. |
| `two-case-repeat` | Consuming sentinel and unsigned-child controls passed before the complete return campaign. |
| `application-return` | Present/absent snapshots passed; returning sentinel was followed by `UnloadImage(INVALID_PARAMETER)` after firmware had already unloaded it. Exact-handle observation replaces that unconditional second unload. |
| `old-qemu` | Return and unsigned-child controls passed; Limine entered Knytos, which then panicked because x2APIC was unavailable. The image used QEMU 7.2 TCG. The native test image now pins Debian trixie and records QEMU 10.0.13. The kernel requirement and deadline are unchanged. |
| `pre-review` and `pre-format` | Nineteen-case repeats passed before the final controller-status review and its Clippy formatting correction. These are not final-source qualification. |

Initial host and target build failures are retained separately in `build-preliminaries`.
They include an incorrect expected long-name checksum, a missing status-extension
import and Clippy style diagnostics. Preliminary manifests preserve original
hashes; complete snapshots of intermediate uncommitted sources are unavailable.
Only the qualified manifest is checked against committed source inputs.

## Open gates

Kernel authority must consume the captured installed record and management
resource through the one-shot preparation path. Independently enforced verifier
rollback protection, authenticated TPM identity and writer exclusion, protected
enrollment, recipient custody and recovery remain required. Native teardown
failure/interruption and allocation-failure injection have not been qualified.
AArch64 firmware execution and physical platforms remain unqualified. The
snapshot owns pre-boot backing; it supplies no kernel physical-release or
principal-refund proof. Private keys, authorization files, TPM state and mutable
VM filesystems are excluded from the public evidence and removed by their owners.
