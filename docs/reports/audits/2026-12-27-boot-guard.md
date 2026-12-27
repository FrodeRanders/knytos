# Native UEFI boot guard qualification, 27 December 2026

The public UEFI guard reads the installed slot/counter record through native
TCG2, verifies its policy and captured artifact selection, and loads the checked
EFI buffer under Secure Boot. The qualified child is a signed sentinel.
This checkpoint adds pre-boot execution evidence for the reader and loader
boundary. SEC-04 remains partial and production trust remains disabled.

The implementation is based on `a0cab79f`. The
[evidence manifest](evidence/2026-12-27-boot-guard/qualification.json) identifies
final and preliminary captures. [Checksums](evidence/2026-12-27-boot-guard/SHA256SUMS)
cover every retained evidence file. The final
[guest result](evidence/2026-12-27-boot-guard/qualified/results.json) records
source hashes, image and firmware identities, signed artifact hashes and each
case's expected result. Build and validation commands are retained with the
[validation record](evidence/2026-12-27-boot-guard/validation.json).

## Accepted scope

The guard owns the TCG2 protocol, installed session and bounded captured inputs
through its child lifetime. The native reader validates complete TPM response
frames, NV metadata and Names before exposing output. It submits reads once and
rejects mutation without transport access. Selection checks the exact installed
record. UEFI receives the checked loader buffer with its full device path.
Rejection and child return terminate through shutdown with a terminal fallback.
The [current contract](../../reference/boot-installation.md#native-read-only-uefi-guard)
defines the file limits and remaining integration obligations.

The final campaign covers 16 cases against disposable x86 OVMF Secure Boot and
software TPM instances, with a fixed 60-second deadline for each guest.

| Control | Required observation |
| --- | --- |
| Valid signed guard and child | Guard entry, policy 7 selection, then sentinel entry |
| Missing TPM | `TpmUnavailable` before selection |
| Missing NV index | Exact `TpmResponse(395)`, before selection |
| Weaker slot attributes | `InvalidNvIndex` before selection |
| Wrong index authorization | Exact `TpmResponse(2466)`, before selection |
| Counter ahead of both slots | `Storage` before selection |
| Corrupt record with a recomputed slot checksum | `MalformedRecord` before selection |
| Invalid policy signature with a recomputed slot checksum | `Policy(InvalidSignature)` before selection |
| Replaced loader, configuration, kernel or management bytes | `ArtifactMismatch` before selection |
| Removed installed management resource | `ArtifactMismatch` before selection |
| Unsigned or foreign-signed guard | Firmware `Access Denied`, no guard entry |
| Unsigned child with its exact hash installed | Policy selection followed by `Load(ACCESS_DENIED)`, no child entry |

The positive serial capture contains these ordered lines.

```text
KNYTOS_BOOT_GUARD public-fixture
KNYTOS_BOOT_GUARD selected policy=7
KNYTOS_BOOT_SENTINEL entered
```

Negative results require the specific rejection and following terminal marker.
Silence, partial lines, unrelated panic, incorrect TPM status, selection before
an input rejection or child entry in a negative case fail qualification. Five
host result-classifier tests exercise those boundaries. The full launch suite
passes 105 checks, including five bounded TPM reader tests and two compile-fail
borrow/ownership examples. Its separate real-TPM integration test remains
explicitly ignored in that ordinary command. Earlier host NV qualification
remains at its own [record](evidence/2026-12-27-boot-installation-nv/qualification.json).
Both UEFI targets build and pass strict Clippy. Launch tests/examples also pass
strict Clippy. Formatting, workflow-input and advisory-gate controls pass, and
the manual builds in two passes.

The complete 210-package lockfile passes the unfiltered advisory gate with
zero vulnerabilities or warnings. The captured report identifies cargo-audit
0.22.2 and RustSec commit `3efcfee55d810116c8a14adfd04077b56cf006b0`.
The new dependencies provide UEFI protocol and entry-point support. The
[dependency reference](../../reference/dependency-advisories.md) records the
current lockfile hash and scanner policy.

## Separate preliminary captures

The first native attempt failed before guest execution. QEMU reported
`Failed to send CMD_SET_DATAFD: Success` while the software TPM was configured
with a separate data socket as well as the control socket. The runner now uses
that data socket only during host provisioning and lets QEMU install its data
connection during guest execution. The original software-TPM stderr was not
retained, which limits attribution. Its QEMU failure and manifest remain in
`preliminary-socket`. The three-case repeat in `preliminary-three-cases` passed.

The first full campaign passed its first 15 cases, then failed because the
harness expected `SECURITY_VIOLATION` for the unsigned child. The captured guard
selected the exact installed child bytes and reported `Load(ACCESS_DENIED)`
without entering the child. `preliminary-status` preserves that failed result
and serial capture. The final predicate requires the observed firmware status.
It also requires exact TPM status codes, replacing the preliminary generic
TPM-error prefix. No case deadline was increased.

Preliminary manifests retain the hashes recorded at the time. Complete
snapshots of those uncommitted intermediate sources are unavailable. Only the
final manifest qualifies the committed source inputs. Private signing keys,
authorization files, software-TPM state and mutable VM filesystems are excluded
from the evidence. Each runner owns its unique container through confirmed
removal, and the worker terminates and reaps its own QEMU and TPM processes.

## Remaining security boundaries

The supplied kernel ELF, configuration and management resource are hashed
inputs. The sentinel does not consume them, enter Knytos, publish kernel trust
or acquire a recipient key. A real loader reopening those paths could observe
changed bytes. Complete integration must preserve the exact selected inputs
through kernel authority publication.

The enrolled certificate authorizes test EFI images but supplies no guard
revision floor. An older image signed by that certificate can still execute.
Production must independently enforce the selected verifier and bind recipient
release to the complete installed selection. Firmware protocol ownership is
also insufficient to exclude an independently privileged TPM writer. TPM
identity, protected authorization, enrollment, concurrent native installation,
interruption and authorized recovery remain unqualified.

AArch64 has compile/lint coverage only. No physical-platform, arbitrary power-loss
or host-resistant software-TPM claim is made. The pinned x86 UEFI build emits
future-incompatibility warnings for SSE target-feature declarations in
`chacha20`, `curve25519-dalek`, `poly1305` and `sha2`. The complete compiler report
is retained as `x86-uefi-future-incompat.log`. The current pinned build and guest
run pass, but those diagnostics remain unresolved.
