# Native boot recipient release

The explicit `recipient-fixture` UEFI feature releases a fresh recipient from a
policy-only software-TPM object, authenticates the installed management resource,
and retires local secret owners before starting the consuming sentinel. It
requires the [native NV fence](boot-installation.md#native-startup-scoped-nv-fence-and-pcr-capture).
Production remains disabled. Kernel secret transfer, authenticated physical TPM
transport, protected enrollment and restart/recovery remain acceptance gates.

The independent [kernel CRB fixture](boot-installation.md#native-tpm-transport-profiles)
now verifies locked NV state and retains its transport through trust publication.
It still uses a compiled public recipient; it neither receives this fixture's
released key nor performs protected kernel-side release. Limine PCR 8/9 binding
at that release phase, native FIFO kernel integration and Arm CRB/discovery qualification remain
required follow-on work.

## Signed enrollment

`CBRKEY01` is exactly 256 bytes. There are no optional fields, alternate roots,
retired decoders or missing-record enrollment paths.

| Bytes | Field |
| --- | --- |
| 0–7 | `CBRKEY01` |
| 8–39 | Complete installation's context-qualified `record_digest` |
| 40–47 | Expected nonzero NV counter, little endian |
| 48–79 | Approved SHA-256 PCR 4 value |
| 80–111 | Approved SHA-256 PCR 7 value |
| 112–143 | Sealed object's SHA-256 authorization-policy digest |
| 144–177 | Exact TPM Name: SHA-256 algorithm ID plus public-area digest |
| 178–191 | Zero reserved bytes |
| 192–255 | Ed25519 signature |

The signature covers SHA-256 of `Knytos TPM recipient release enrollment v1\0`
followed by bytes 0–191. Verification uses the independently supplied validated
bootstrap anchor, not a key selected by the record. It checks complete installed
identity and the captured counter before exposing `VerifiedEnrollment`. A PCR
snapshot alone cannot produce that authorization.

The fixture's trusted provisioning owner approves one exact signed guard and
firmware-variable image, captures PCRs while that image rejects missing release
enrollment, then separately signs enrollment. The release boot verifies that
signature before recipient commands. Both phases use the same staged image and
variable template. This is disposable host-authorized provisioning, not a
production attestation, physical TPM enrollment or general event-log verifier.

## Policy, ownership and use

`FencedNv::installed_snapshot` captures the counter, exact active slot and full
record using complete-slot/stable-counter rules. A private firmware adapter
supplies only that captured record to policy selection; filesystem modules never
establish its installed expectation. The fence stays in its terminal parent
frame while selection borrows the captured record.

Release is one-shot per fence. It reads the fixed persistent object
`0x81000040`, requiring the enrolled Name, recomputed public-area digest, exact
`KEYEDHASH`/SHA-256/NULL-scheme shape, 32-byte unique field, policy digest and
`fixedtpm|fixedparent` attributes. Password object authorization is excluded.
The persistent object is borrowed, not unloaded or evicted by the guard.

A fresh policy session requires approved PCR 4/7 values through `PolicyPCR`,
the captured counter through `PolicyNV`, sixteen ordered 32-byte operands covering
the entire selected record at active-slot offsets 8–519, and command code
`TPM2_CC_Unseal`. The TPM evaluates this policy against the sealed object's policy.
A signed enrollment update alone cannot rewrite that object. Resource replacement
or a new counter needs a coherent installation/sealed-object update; this fixture
qualifies rejection of an incoherent combination, not that update transaction.

One operation owns the fence borrow, policy-session phase, last submitted command
and erasing key arena. A session is adopted once from a completely validated
`StartAuthSession` response. Unknown creation remains `StartSubmitted`; confirmed
identity remains owned through `Live` and `Flushing`. No error or destructor
retries, flushes an uncertain handle, releases the transport or substitutes a
different enrollment or recipient.

`Unseal` uses `continueSession`. Complete parameter and authorization areas must
validate before copying exactly 32 private bytes. One `FlushContext` must then
return a valid success response before `ReleasedRecipient` is exposed. Failure
retains the session/fence phase, erases the local key and blocks transport reentry.
The native caller terminates in that frame. Command/response arenas erase on exit;
there is no raw private-key accessor.

Consuming `open_management` checks the recipient's public binding to authenticated
installed policy and opens its exact signed HPKE resource. It erases the recipient
before exposing `ReleasedManagement`, which keeps the prepared erasing profile
with the fence borrow. The native fixture drops that profile outside kernel/IRQ
guards and reports retirement before child loading. Only the original encrypted
resource is passed to the sentinel. Local owned-buffer erasure does not qualify
firmware copies, registers or physical-media erasure.

## Qualification and running

Prepare pinned repository-local Secure Boot tools and make Docker available.
The kernel input is retained and hash-checked by the sentinel without execution.

```sh
python3 -B scripts/run-boot-release-test.py --output target/boot-release-run \
  --kernel target/x86_64-unknown-none-knytos/release/knytos
```

The runner owns a network-isolated container, fresh private recipient and TLS
credentials, initialization/capture/provisioning phases and per-case TPM state
copies. Each guest has a 60-second evidence deadline. Mutations are submitted
once; uncertain completion is terminal. Container disposal must be confirmed
before overall success. File-only secret inputs, private TPM blobs and emulator
state remain temporary and are excluded from evidence.

The [native qualification record](../reports/audits/2026-12-28-boot-release.md)
covers release/use, a changed correctly signed guard image, invalid/missing
enrollment, missing object, changed management state and advanced counter. Host
fault tests cover every command boundary, malformed object/session/secret/flush
responses, retained phase, blocked replay and local key erasure.

TPM commands use a policy session without an authenticated, salted or
parameter-encrypted physical channel. Private material crosses the software
transport in plaintext. Public fixture roots/passwords and initial provisioning
key files do not provide production custody. Production must protect TPM identity
and transport, enrollment authority, object replacement, hierarchy deletion/reset,
firmware variables and interrupted/competing installation across restart.
ExitBootServices, kernel secret consumption, AArch64 execution and physical
behavior remain unqualified. SEC-04 stays partial.
