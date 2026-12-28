# Native TPM recipient release, 28 December 2026

The explicit `recipient-fixture` UEFI guard now releases a fresh recipient from
a policy-only TPM object under the retained NV fence, authenticates the exact
installed encrypted P-384 management resource, and retires local secret owners
before child entry. Separately signed enrollment binds complete installed state,
approved PCRs and the object's exact Name/policy. No plaintext secret is passed
to the sentinel or kernel. SEC-04 remains partial and production disabled.

This batch starts at `2a69c99d`. The
[final manifest](evidence/2026-12-28-boot-release/qualified/results.json) records
seven passing native controls, approved image/variable identities, all relevant
source hashes and public artifact identities. The
[validation record](evidence/2026-12-28-boot-release/validation.json) and
[checksums](evidence/2026-12-28-boot-release/SHA256SUMS) cover retained evidence.
The [current contract](../../reference/boot-recipient-release.md) defines the
256-byte signed grammar, phase ownership, limits and reproduction command.

## Qualified boundary

The trusted host provisioning owner stages one exact signed guard and firmware
variable template. That guard acquires the native fence, captures PCRs, selects
the installed record and rejects missing release enrollment. The host then
provisions a policy-only `fixedtpm|fixedparent` object containing a fresh private
recipient and separately signs enrollment. The release boot receives the same
guard/variable image, with no runtime expectation-learning fallback.

The native adapter validates the enrolled persistent object's public Name,
policy and exact keyed-hash attributes. It starts one fresh policy session and
executes `PolicyPCR`, counter and sixteen complete-record `PolicyNV` operands,
then `PolicyCommandCode(Unseal)`. Complete Unseal response framing precedes key
copying; confirmed `FlushContext` precedes `ReleasedRecipient` exposure.

One operation owns the fence borrow, typed session phase, last submitted command
and erasing key arena. On error, local key bytes erase and the complete session/
fence phase remains inert and terminal. No destructor retries, flushes an
uncertain handle or releases the transport. Successful consuming management
preparation checks recipient public binding, authenticates the signed HPKE
resource, erases the key and retains the profile with its fence borrow. The
fixture retires that owner before child loading, outside kernel/IRQ guards.

| Native control | Observed outcome |
| --- | --- |
| Valid enrollment, measured image and installed state | TPM release succeeds; installed management authenticates; owners retire before snapshot verification/child entry. |
| Different correctly signed guard image | Firmware admits it under the same certificate policy. Enrolled PCR expectations remain unchanged; `PolicyPCR` (`0x17f`) rejects `0x1c4` before key use. |
| Corrupt enrollment signature | Signature rejection before recipient commands or management preparation. |
| Missing enrollment | Explicit `Files(NOT_FOUND)` rejection; no enrollment fallback. |
| Missing persistent object | `ReadPublic` (`0x173`) rejects `0x18b`; no replacement is created. |
| Changed management bytes and complete record under the identical signed boot policy | The host signs enrollment approving the changed record but keeps the original object. Policy evaluation reaches `Unseal` (`0x15e`), which rejects `0x99d`; no management use or child entry. |
| Counter advanced to 3, with coherent retagged slot and signed enrollment | Original sealed-object policy still requires counter 2; `Unseal` rejects `0x99d`. A signed enrollment update alone does not rewrite the object policy. |

The management control explicitly compares both signed policy files byte for
byte. Their shared SHA-256 is
`cc1b243d859d69457929b8ea258644c42057f04d321d44c58b0d1aaf97a7c3c4`.
The final public records, policy and encrypted resource are retained under
`qualified/public`. The changed resource is a bounded ciphertext extension;
this control tests complete-state/object-policy binding, not a successful TLS
credential rotation.

Valid serial ordering is `fence acquired`, the PCR capture, `selected policy=7`,
`recipient enrollment verified`, `recipient management authenticated`,
`recipient owners retired`, then sentinel snapshot verification and entry.
TPM rejection cases require the exact command-code marker, exact error and
matching terminal line. Partial output, missing prerequisites, unrelated errors
and unexpected secret use do not pass. Each guest retains the 60-second evidence
deadline. Capture/provisioning and campaign subprocess bounds are separate.

## Artifact identity

The approved signed guard's whole-file SHA-256 is
`c3b481e654896c0148813e3792e8fb55705dc262f856c98800f6318a79925df1`;
the approved variable-template SHA-256 is
`66dcdae90d13b5ec0cbda6454077505e2a49b2c443572a0823d8f4dbaa256371`.
The alternate guard changes a covered COFF timestamp before signing with the
same certificate, preserving application behavior. Its whole-file SHA-256 is
`939a72ae14becfa2d828af0d97b213c16bb2963999fad5e7d0c49d61b6b5fcc5`.

Approved PCR 4 is
`4e4651339cfade47a67e656ce2a790fbe0fe39df0b1267d3f36de6c2f1bc65b4`;
PCR 7 is
`dc55b6e1da4ec98c6e079ee6e24529f1bdb0c9062fd9fc2a28525b95f0fa3423`.
The alternate guard reports a different PCR 4 while PCR 7 remains unchanged.
The sealed policy digest is
`404500bde05e7c1efa5df203ada6432c832f2aa64a5bd54e66778d73de1a6dd4`;
its enrolled Name is
`000b4629d3e3861b5ed1d7a820e731c367ca6053fb329e5271eb4d49b393c8d9d52e`.
Enrollment file SHA-256 is
`3c828b4cb03739f8001a4859172282b197481c4c9eae2aca5990fbd10619eec8`.

OVMF code SHA-256 remains
`1a46295574430cfb7f825ee3e4dc64b052acbef08e310377ed7c64cb757a9dc1`;
the container identity is
`sha256:5a9a55726538fbf8a0944475c1f05308a6b3c9c3c704ea1f2939b0872494af91`.
Exact package revisions are retained in `qualified/packages.txt`: QEMU 10.0.13,
OVMF 2025.02, swtpm 0.7.1, libtpms 0.9.2 and tpm2-tools 5.7.

## Validation and remaining work

All 119 launch host checks pass, including six new recipient tests and the
existing compile-fail checks. The ordinary real-NV integration test remains
separately ignored. Fault tests cover every one of the 24 command boundaries,
truncated/extended/malformed object, nonce, session, Unseal and flush responses,
uncertain session creation, failed flush after key receipt, parent blocking,
one-shot release and wrong-recipient refusal. Local retained key arenas are
zero after failure. Twenty-two focused Python checks pass.

Five separate native regressions pass for fenced valid/return/authorization
paths and ordinary valid/unsigned-child paths. Strict Clippy passes for launch
tests/examples and both x86/AArch64 UEFI recipient builds. Formatting and the
two-pass manual build pass. AArch64 compile checks do not qualify execution.
Known x86 UEFI dependency future-incompatibility warnings remain open. No
dependency versions change and no new advisory scan is claimed.

Earlier passing native captures remain separate from the final capture; their
manifests identify intermediate uncommitted sources, whose full snapshots were
not retained. Setup diagnostics preserve an initial missing test-only `std`
import and a strict-Clippy constant-chunk lint, both corrected before final
qualification. No native campaign failed. The earlier oversized-operand TPM-tool
crash remains an unresolved tooling limitation; this adapter uses bounded operands.

Per-case copies of provisioned software-TPM state supply isolation, not rollback
protection against the host. Initial trusted provisioning holds private key
files. Disposing them does not prove heap/register/media erasure. TPM private
object blobs, authorizations, private keys and emulator state are excluded from
evidence. The transport is not authenticated, salted or parameter encrypted;
private material crosses the software channel in plaintext. Public fixture
roots/passwords provide no production custody.

Protected platform/TPM enrollment and transport, object replacement, hierarchy
deletion/reset, firmware-variable rollback, interrupted/competing installation
and recovery across restart remain open. The fixture authenticates management
locally and passes only ciphertext to its child. ExitBootServices, protected
kernel secret consumption, AArch64 execution and physical qualification remain
separate gates. No finding is closed by this batch.
