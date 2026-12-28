# Native boot NV fence and PCR observations, 28 December 2026

The explicit `fenced-fixture` UEFI guard now acquires and verifies the
startup-scoped NV write fence before installed selection, then captures firmware
SHA-256 PCRs 4 and 7 before child loading. It retains the complete transport,
authorization and attempted phase through rejection and child use. No recipient
is released. SEC-04 remains partial and production remains disabled.

The batch starts at `52b5908f`. The
[final manifest](evidence/2026-12-28-boot-fence/qualified/results.json) records
13 passing native cases, all relevant source identities, signed artifact hashes,
firmware and container identities. The
[validation record](evidence/2026-12-28-boot-fence/validation.json) and
[checksums](evidence/2026-12-28-boot-fence/SHA256SUMS) cover retained captures.
The [current contract](../../reference/boot-installation.md#native-startup-scoped-nv-fence-and-pcr-capture)
defines the API, profile and reproduction command.

## Ownership and qualification

`PendingFence::acquire(self)` validates all three exact written/unlocked
definitions before mutation, submits one password-authorized `NV_WriteLock` per
index, then validates all three exact locked definitions and recomputed public
Names. The response parser requires exact framing, empty parameters and the
standard password-session response. Command/response arenas erase on exit.
This is standard TPM command integration, with no new cryptographic algorithm.

Attempt counts include the command whose response failed. Failure returns an
inert complete `FenceFailure` with no retry or transport extraction API.
Abandonment retains the transport without protocol close, unlock or resubmission.
The installed store borrows `FencedNv`; observation errors block its parent
against further transport use, including a replacement store. Mutation methods
reject without entering transport. The UEFI frame retains authorization and the
fence through termination, outside kernel/IRQ guards.

PCR capture accepts exactly the requested SHA-256 PCR 4/7 selection, two 32-byte
values and an update counter, rejecting partial, malformed or extended replies
before exposing output. It is an observation type, not a protected enrollment or
release expectation. Protected provisioning must bind independently approved
expected values to the intended measurement phase and complete selected state.

The host controls exercise every acquisition command boundary, prelocked state,
missing locked postconditions, truncated/corrupt lock and PCR replies, transport
errors, parent blocking and lexical-scope abandonment. Destructor counters verify
transport retention without any later command. These are controlled transport
failures, not physical interrupted-write or TPM reset qualification.

| Native controls | Observed outcome |
| --- | --- |
| Valid fenced guard and snapshot | Complete fence, PCR observation, installed selection, child snapshot verification and entry, in that order. |
| Returning child | Same ordering, followed by confirmed snapshot retirement and terminal `Returned`. |
| Unsigned child | Fence and selection succeed; firmware denies loading; snapshot retires before terminal rejection. |
| Corrupt installed record | Fence and PCR capture succeed; malformed record rejects before selection or child entry. |
| Wrong attributes or ordinary unfenced media | Metadata rejects with zero attempted locks, before fenced observation or selection. |
| Wrong NV authorization | Exactly one attempted lock; TPM response `0x9a2` is preserved, without fenced observation or selection. |
| Default read-only guard against the new profile | Exact-profile rejection; no implicit selection of the fenced adapter. |
| Alternate signed fenced guard | Valid fence and child entry; PCR 4 differs from the original while PCR 7 remains unchanged. |
| Four independent read-only regressions | Present/absent management snapshot, returning-child retirement and unsigned-child rejection pass. |

Representative valid ordering is `fence acquired`, the complete `pcr4=...`
line, `selected policy=7`, `snapshot verified`, then `entered`. Wrong
authorization reports `fence rejected attempted=1`,
`rejected State(TpmResponse(2466))` and its matching terminal marker. Partial
lines, wrong phase counts, missing prerequisites and unrelated failures do not
pass classification. The per-guest deadline remains 60 seconds.

## Measured-image control and artifact identity

The two guard images differ by a covered COFF timestamp before signing with the
same authorized certificate. Application behavior is preserved. The final
observations, both before child loading and with PCR update counter 124, are:

| Observation | Original guard | Alternate guard |
| --- | --- | --- |
| PCR 4 | `3a3f53ce7f46bfd705e50d5b7ce7b0d8697a56b3eaabd22b581eb46699140588` | `51bac7755b8a3f363bffd691f8bd9a25cfde54e3415494d43288f24013f032f0` |
| PCR 7 | `b8fa22b8e158fe75f1c37896500d0552cf54ef85a1470c4d3cdeb2ef52b97e62` | Same |

The signed fenced guard's whole-file SHA-256 is
`a3fdd6e1ee271a623f233c66bc3e283296fe1019f5cc5261a9a0081088e4b9a1`;
the alternate is
`40ccefbd707a1f5b986fedcf54ff5b5b52fd417b4db949bea0834eca95fb1850`.
The manifest records all other artifacts, including the previous handoff kernel
bytes, retained and hash-checked by the sentinel without execution.

OVMF code SHA-256 is
`1a46295574430cfb7f825ee3e4dc64b052acbef08e310377ed7c64cb757a9dc1`;
container identity is
`sha256:5a9a55726538fbf8a0944475c1f05308a6b3c9c3c704ea1f2939b0872494af91`.
Packages are QEMU 10.0.13, OVMF 2025.02, swtpm 0.7.1, libtpms 0.9.2 and
tpm2-tools 5.7; exact distribution revisions are in `qualified/packages.txt`.
Each case has fresh TPM state and copied disposable firmware variables. This
campaign uses explicit certificate-policy controls, not the separate hash-only
image-policy campaign. It does not interpret a complete firmware event log or
authenticate a physical TPM.

## Validation and remaining work

All 113 launch host checks pass, including the five new fence tests and two
compile-fail checks. The ordinary real-NV integration test remains separately
ignored. Nineteen focused Python checks pass. Strict Clippy passes for launch
tests/examples and both x86/AArch64 UEFI fenced builds. Workspace formatting and
the two-pass manual build pass. AArch64 compile checks do not qualify execution.
The known x86 UEFI dependency future-incompatibility warnings remain open.
Dependency versions are unchanged; no new advisory scan is claimed.

The first nine-case native campaign also passed and is retained separately.
Intermediate uncommitted sources are identified by their hashes; complete source
snapshots were not retained. Setup diagnostics separately preserve a host command
run from the repository that inherited kernel `build-std` and failed with
duplicate `core` language items. The corrected host command ran from outside that
configuration. Initial strict Clippy rejected explicit drops of inert owner types
in tests; lexical scopes preserve the same abandonment checks and pass. Neither
setup failure is a native rejection control. No native campaign failed.

The fence excludes ordinary NV writes only within one TPM startup. Hierarchy
deletion/reset, competing or interrupted installation, restart/recovery and
firmware-variable rollback remain unqualified. Existing host software-TPM write
rejection tests remain separate from this native acquisition campaign. Public
fixture passwords and roots do not provide production platform/TPM authentication
or a protected bus. ExitBootServices, transferred kernel ownership, native
recipient release/erasure, protected measurement enrollment, AArch64 execution
and physical-platform behavior remain open. No finding is closed by this batch.
