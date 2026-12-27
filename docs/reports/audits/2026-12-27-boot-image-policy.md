# Firmware image authorization, 27 December 2026

A disposable hash-only UEFI `db` rejects a historical guard and distinct images
despite their valid signatures from the certificate trusted by the previous
fixture. The final native campaign passes 17/17 controls. It also demonstrates
an important remaining boundary: an enrolled child executes directly without
the guard. Image authorization establishes membership, not invocation order.
SEC-04 remains partial; production remains disabled.

This batch starts at `4d69dd94`. The
[final manifest](evidence/2026-12-27-boot-image-policy/qualified/results.json)
records every case, source hash, signed artifact identity, firmware and container
identity. [Checksums](evidence/2026-12-27-boot-image-policy/SHA256SUMS) cover retained
evidence. The [current contract](../../reference/boot-installation.md#firmware-image-authorization)
describes construction, reproduction and remaining integration gates.

## Qualified boundary

The fixture removes all certificate authority from `db` and enrolls only the
guard and child loader's Authenticode SHA-256 identities. It retains PK, KEK,
dbx and other variables exactly, requires Secure Boot enabled, validates complete
bounded EFI signature lists and the exact selected hash set, then publishes the
candidate variable image. The established pinned `osslsigncode` verifies signed
inputs and computes PE/COFF image digests. No new cryptographic implementation
or custom PE hash algorithm is introduced.

The native QEMU/OVMF/software-TPM campaign uses a fresh variable copy, fresh
TPM state and a read-only source disk for every case. The unchanged guest
deadline is 60 seconds. Complete ordered diagnostic lines establish verdicts;
timeouts, partial output and unrelated panics do not pass. Processes and the
network-isolated container are disposed before the campaign passes.

| Control | Observed outcome |
| --- | --- |
| Selected guard and child under hash-only `db` | Guard selects policy 7; child verifies the complete captured snapshot and enters. |
| Distinct guard, correctly signed by the same certificate | Firmware denies entry under image policy; certificate-policy control executes it successfully. The difference is a covered COFF timestamp, preserving application behavior. |
| Historical guard from `ff661e92f410d96e8adf06b65f72000f1c85e709`, signed by that certificate | Firmware denies entry under image policy. Certificate policy starts it; with the TPM deliberately absent, its own exact `TpmUnavailable` rejection proves execution. |
| Distinct child, correctly signed by the same certificate and exactly installed in TPM state | Guard selection succeeds; firmware denies child loading; the guard confirms snapshot retirement before terminating. Certificate-policy control verifies the snapshot and enters. |
| Current guard/child unsigned or signed by the foreign certificate | All four image-policy cases enter successfully. Authenticode identity excludes checksum and signature-table material; the installed child still matches its whole-file digest. |
| Directly boot the enrolled child | Firmware starts it without the guard. The sentinel rejects `SECURITY_VIOLATION` because its device is not the expected RAM disk. This proves admission without parent execution, not authenticated parent enforcement. |
| Existing certificate-policy regressions | Valid snapshot and consuming return pass; unsigned/foreign guard entry and unsigned child loading reject. |

Representative diagnostics are retained in each case's serial log. The retired
guard denial reports `BdsDxe: failed to load Boot0001 ...: Access Denied` and no
guard banner. The certificate control reports the guard banner followed by
`KNYTOS_BOOT_GUARD rejected TpmUnavailable` and its matching terminal marker.
Direct child entry reports `KNYTOS_BOOT_SENTINEL rejected SECURITY_VIOLATION`
without any guard marker.

## Artifact identity and validation

The final enrolled Authenticode SHA-256 identities are:

| Image | Identity |
| --- | --- |
| Guard | `136bb29b51f25c4dd5a843275ed9bda702bce130f84854a294439f20bffe54c1` |
| Child sentinel | `3d32d4061ba143d9d96d09828455392ad07e6f83003e49ba51fa0cea5f5c23d0` |
| Excluded historical guard | `c286896cbc1e02217b3cdd42e6b8c4a3cd518de89079fc16c7f5eb8ac74ce370` |

The historical build's
[provenance](evidence/2026-12-27-boot-image-policy/retired/provenance.json)
identifies all original source files, the isolated workspace and pruned lockfile.
Its 51 dependency identities all match the historical lockfile; no package
source/version/checksum changes are accepted. The unsigned result's whole-file
SHA-256 is `0d38fabbd4bb395dbb8d1a6701aab63e921bbf0551f0f3a44aebedc7b2cbc33d`.
The original source remains in that Git revision; the builder adds no historical
execution path to current firmware or kernel code.

OVMF code SHA-256 is
`1a46295574430cfb7f825ee3e4dc64b052acbef08e310377ed7c64cb757a9dc1`.
The container identity is
`sha256:5a9a55726538fbf8a0944475c1f05308a6b3c9c3c704ea1f2939b0872494af91`.
Packages are QEMU 10.0.13, OVMF 2025.02, swtpm 0.7.1, libtpms 0.9.2 and
tpm2-tools 5.7; exact distribution revisions are in `qualified/packages.txt`.
The sentinel retains and verifies the previous handoff kernel bytes with SHA-256
`6b32c9a3eca814ca16e1645288950bdfe600fd35ac5f346111fb6efad0af9076`.
This campaign does not execute the kernel or qualify new kernel behavior.

[Validation](evidence/2026-12-27-boot-image-policy/validation.json) records the
27 focused Python checks, Python syntax, workspace formatting and two-pass
manual build. The four policy tests exercise incomplete lists, wrong authority
types/owners, duplicates, excess identities, missing or disabled enrollment,
changed platform authority and mismatched digest reports. Native classifier
checks require exact complete evidence. No Rust runtime sources or dependency
versions change. The existing x86 UEFI dependency target-feature warnings remain
open; this batch does not claim another advisory scan or AArch64 execution.

## Remaining work

Protect firmware-variable administration and rollback, authenticate the platform
and TPM, exclude independent installation writers and settle recovery across
firmware and NV updates. The current two stores have no shared atomic commit.
Bind recipient release and kernel authority to the authenticated complete chain,
its selected installation and entry ordering. An allowed child must not acquire
that authority merely because firmware admits its image. A RAM-disk path node
alone supplies no such proof.

The QEMU host can restore entire variable and TPM state files. Public fixture
keys, ordinary TPM password authorization and public recipient material do not
provide production custody. Interrupted/competing installation, chain replay,
key release, AArch64 and physical-platform behavior remain separate acceptance
gates. No finding is closed by this fixture.
