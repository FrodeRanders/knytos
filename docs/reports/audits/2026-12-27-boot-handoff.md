# Captured-state kernel handoff qualification, 27 December 2026

The public x86 `boot_handoff_test` kernel consumes the guard's complete captured
installation. It verifies the delivered loader, configuration, executable and
management bytes against installed state, authenticates/decrypts management
before artifact-key selection, and retains complete installation identity
through one-shot policy publication. The prepared management owner moves into
the existing composition path. SEC-04 remains partial and production disabled.

The batch starts at `069ad89f`. The [qualification manifest](evidence/2026-12-27-boot-handoff/qualification.json)
identifies final and preliminary captures. The [final result](evidence/2026-12-27-boot-handoff/qualified/results.json)
records kernel and signed-bundle hashes plus kernel source identities. Its
[guest result](evidence/2026-12-27-boot-handoff/qualified/guest/results.json)
records guard/transport sources, firmware/image identities and every case.
[Checksums](evidence/2026-12-27-boot-handoff/SHA256SUMS) cover retained evidence.
The [validation record](evidence/2026-12-27-boot-handoff/validation.json) records
commands and the ordinary-profile checks. The [current contract](../../reference/boot-installation.md#kernel-captured-state-adapter)
defines the adapter's assumptions and ownership boundary.

## Qualified scope

The fixture's module grammar requires one installed record, loader and
configuration, plus optional management. It checks count, identity, duplicates,
size and required presence before opening state. The independent kernel anchor
and cluster validate the policy, while Limine's executable-file response supplies
the actual kernel bytes for complete artifact comparison. There is no compiled
installed-policy snapshot or embedded management input in this mode.

`PreparedBootTrust`, the selected boot slot and the published view retain the
complete installation digest alongside policy identity. Missing or changed
installation identity rejects even when the policy and recipient match. A held
plaintext profile rejects before policy locking. Composition transfers it outside
the lock and restores it to rejected ownership. The native held-profile control
uses the same already-open owner, checking its pointer, length and installation
identity after unstarted rejection. It does not decrypt a second profile.

The final campaign passes nine cases with a fixed 180-second deadline per guest.

| Case | Required result |
| --- | --- |
| Present management | Complete selection, authenticated prepared profile, held-owner rejection, resource consumption, policy 7 publication and scoped identity controls |
| Absent management | Complete selection agreeing with recorded absence, no prepared profile, policy 7 publication and scoped identity controls |
| Missing installed-record module | `modules rejected: MissingModule` |
| Duplicate configuration module | `modules rejected: DuplicateModule` |
| Unknown module identity | `modules rejected: UnknownModule` |
| Policy bytes mislabeled as the installed record | `modules rejected: Size` |
| Installed management omitted from modules | `selection rejected: ArtifactMismatch` |
| Installed management with invalid signature | `management rejected: Signature` |
| Validly signed management for another policy | `management rejected: WrongPolicy` |

Every negative case requires the exact kernel panic diagnostic before artifact
selection, name-service startup or policy publication. Positive captures require
complete ordered markers, including the deferred identity controls after
publication. Silence, transport failure, sentinel success, partial output,
unrelated panic or publication without prerequisites cannot qualify a result.

The selected installation carries policy 7 under the public fixture keys.
The runner creates disposable P-384 management credentials, seals them to that
policy, rebuilds test-mode services, signs a private bundle copy under the
fixture artifact root and builds the actual release kernel. Its assembly check
verifies 252 native entries. Credential files remain owned through guest and
container teardown, then disappear with their temporary directory. Network TLS
and credential validity/revocation are not exercised by this campaign.

The shared launch suite passes 108 checks, including three module-grammar tests
and two existing compile-fail ownership examples. Its separately provisioned
TPM test remains explicitly ignored by that ordinary command. Three handoff
result-classifier tests, seven guard classifier tests and six workflow-input
controls pass. Strict Clippy passes for the handoff kernel and launch tests/
examples, and for ordinary x86/AArch64 minimal kernels. Formatting passes and
the manual builds in two passes. Actual mixed-fixture and mixed-management
builds reject with their required source-selection diagnostics.

The complete dependency lockfile is unchanged from the [210-package advisory
qualification](evidence/2026-12-27-boot-guard/dependency-advisories.json). No fresh
advisory scan, supply-chain closure or broader resource/cleanup acceptance is
claimed. Existing unresolved incidents retain their dispositions.

## Separate preliminary scopes

`first-two` passed present and absent management before the complete identity
review. `pre-identity-nine` passed the nine basic handoff controls. Those captures
qualify their earlier scopes, not complete installation identity through final
publication. Review added that identity to preparation, selection and published
views, plus missing/changed-identity controls under the same signed policy.

`early-verdict` failed after successful profile-owner rejection, consumption and
policy publication. Its harness demanded the scoped identity-test marker before
publication. The tests actually execute in the deferred suite after service
launch. The final predicate waits for that documented order under the same
180-second deadline. It does not waive the marker or accept publication alone.
The failed capture remains separate from the passing repeat.

Preliminary manifests retain their original source hashes. Complete snapshots
of those uncommitted intermediate sources are unavailable. Final source identities
are checked against staged content. Routine classifier development failures
are summarized separately in validation; they supply no guest qualification.
Private signing keys, credential/profile plaintext, private TPM state and mutable
VM filesystems are excluded from public evidence.

## Remaining boundaries

The kernel's `CapturedRecord` is a trusted ABI adapter, not an authenticator for
arbitrary Limine modules. This fixture assumes the enrolled guard/loader origin
and installation fence. It does not independently authenticate the TPM in the
kernel, settle concurrent writers or prevent older signed verifiers from
running. Its recipient remains publicly known test material, with no production
key release or custody. Production enrollment, verifier rollback protection,
writer exclusion/recovery and recipient custody remain required.

Kernel execution coverage is x86 only; the captured-state feature explicitly
rejects other architectures. The ordinary AArch64 compile/lint check supplies no
native handoff qualification. Physical platforms, arbitrary power loss, forced
abort erasure, wider destructor/IRQ contexts and combined pressure remain open.
The model's authenticated-platform/storage assumptions are not a refinement
proof of this concrete adapter. Inherited module/executable backing stays
outside runtime adoption and provides no physical-release or refund receipt.
