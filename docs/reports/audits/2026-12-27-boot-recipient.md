# Host TPM recipient release, 27 December 2026

A fresh private recipient is sealed under a policy requiring synthetic PCR
values, the complete installed selection and `TPM2_CC_Unseal`. Startup-scoped
write locks fence the counter and both NV slots through release. The released
key authenticates the exact installed encrypted P-384 management resource.
The final host campaign passes 15/15 controls. Three native regressions preserve
the independent public guard fixture. SEC-04 remains partial; production remains
disabled. This is not native chain-bound custody qualification.

The batch starts at `da26af14`. The
[final manifest](evidence/2026-12-27-boot-recipient/qualified/results.json)
identifies sources, container and public inputs. The
[worker result](evidence/2026-12-27-boot-recipient/qualified/worker-results.json)
and command diagnostics retain TPM enforcement evidence independently of the
outer release consumer. [Checksums](evidence/2026-12-27-boot-recipient/SHA256SUMS)
cover the archived evidence. The
[current contract](../../reference/boot-installation.md#host-recipient-release-and-boot-time-write-fence)
defines the scope and reproduction command.

## Qualified policy and fence

The provisioning owner generates a random 32-byte recipient in a restricted
temporary directory. Its public identity is bound into the signed policy and
the management resource is encrypted to it. Fixture signing roots remain public;
the private recipient is neither compiled into the guest nor archived.

The separate host NV profile uses the same slot/counter layout with
`write_stclear` on all three indices. Initialization writes both slots and
increments the counter to 2. Each index is locked once; locked public metadata,
the captured counter and complete active slot are read back before release
policy construction. Public names include the locked index attributes. The
policy requires:

1. SHA-256 PCRs 4 and 7 matching explicit captured fixture values.
2. The counter equal to the expected big-endian value 2.
3. Sixteen ordered 32-byte equality operands covering all 512 record bytes at
   active-slot offsets 8 through 519, including the complete management digest.
4. The Unseal command code.

The sealed object explicitly has `fixedtpm|fixedparent` and no `userwithauth`.
Policy creation uses established `tpm2-tools`; the runner implements no TPM
policy hashing or new cryptographic algorithm. The
[tool documentation](https://tpm2-tools.readthedocs.io/en/stable/man/tpm2_create.1/)
explains the policy-only authorization distinction.

| Controls | Observed result |
| --- | --- |
| Complete policy and locked state | Releases exactly the enrolled private recipient. |
| Empty-password unseal | `0x12f`; no released bytes. |
| PCR-only incomplete policy | `0x99d`; no released bytes. |
| Wrong expected counter or changed management digest with the same signed policy | `PolicyNV` rejects `0x126`. |
| Wrong NV authorization | `PolicyNV` rejects `0x9a2`. |
| Counter increment and writes to either slot after complete policy evaluation | All reject `0x148`; a subsequent release under unchanged state succeeds. |
| PCR extension after complete policy evaluation | Unseal rejects `0x128`, demonstrating the use-time PCR-change check. |
| New policy session with stale expected PCR values | `PolicyPCR` rejects `0x1c4`. |
| Released key consumed through installed-state verification | Authenticates/decrypts the installed management resource. |
| Different recipient or 31-/33-byte private inputs | Reject before management preparation. |

Command failures require both a real TPM diagnostic and the exact expected
response code. Success, process crashes, missing files and unrelated TPM errors
cannot qualify a negative control. The worker has a 300-second enclosing command
bound; individual TPM tools have 30-second bounds. Accepted mutations are not
retried. Container disposal is confirmed before overall success.

The final release policy digest is
`9577e257d95a300a0c41238fa982c5b63d99f77315f687ebaf62bfed1f6645e0`.
Installed-record SHA-256 is
`a7279488567995e1d19b5db07baf791ca3833f80a4a5d8ca02df4e6c0934b4ad`;
encrypted management SHA-256 is
`3d1a645e7486d3e4d532038ed3ae0756d442a13608fcbc194af5d33455c315bc`.
The container is
`sha256:5a9a55726538fbf8a0944475c1f05308a6b3c9c3c704ea1f2939b0872494af91`,
with swtpm 0.7.1, libtpms 0.9.2 and tpm2-tools 5.7; exact distribution revisions
are retained in `qualified/packages.txt`.

## Preserved failure

The [first campaign](evidence/2026-12-27-boot-recipient/oversized-operand/results.json)
failed before sealing or releasing a recipient. `tpm2_policynv` received one
512-byte operand at active-slot offset 8 and terminated with signal 11. Its
command log and Python failure capture are retained. The process did not return
a TPM rejection. No core dump or internal stack was captured, and the precise
cause and broader tool robustness remain unqualified.

The adapter now checks a 32-byte maximum before tool submission and compares
the record through complete bounded operands. The initial bounded passing run
is retained separately from the final source qualification. These intermediate
uncommitted sources are identified by their manifests; complete source snapshots
were not retained. The passing repeat does not close the tooling incident.

## Validation and remaining work

[Validation](evidence/2026-12-27-boot-recipient/validation.json) records 108 launch
host checks, including compile-fail checks, with the separate real-NV integration
test still ignored in that ordinary host run. Strict example Clippy, workspace
formatting, 17 focused Python checks and the two-pass manual build pass. The
native regression cases are valid capture, returning-child retirement and
unsigned-child rejection. They exercise the existing public recipient fixture;
they do not execute the new release policy. Dependency versions are unchanged,
and this batch claims no new advisory scan.

PCRs are extended by the trusted host test with public synthetic labels.
Firmware event origin, exact native entry ordering and authenticated TPM identity
are unqualified. The host NV profile is separate from the current native reader;
it is never selected by fallback. The startup-scoped locks do not prevent
authorized hierarchy deletion, protect across restart, or settle interrupted or
competing installation. The software transport supplies no qualified physical
channel authentication or parameter encryption. Trusted provisioning initially
holds plaintext key files; disposal does not prove media or Python heap erasure.

Native guard/kernel release must authenticate the measured complete chain and
platform, capture protected enrollment, acquire and verify the whole writer
fence, retain it through key use, and consume released secret ownership with
defined erasure. Hierarchy/reset/restart exclusion, recovery, firmware-variable
rollback, cross-store installation, AArch64 and physical behavior remain open.
Public policy/TPM objects, encrypted resources and logs are evidence; private
keys, authorizations, private object blobs and software-TPM state are excluded.
