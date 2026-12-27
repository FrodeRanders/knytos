# Complete boot installation

`knytos_launch::trust::installation` implements the shared transaction core
for one complete boot selection. It binds the signed policy and exact loader,
configuration, kernel and optional management resource. The core requires a
trusted `ProtectedStore` implementation. No platform backend or production
boot selector currently implements that interface. Production remains disabled.

## Authority and storage

The adapter must authenticate the platform, administrator and staged artifacts
before calling this API. A hash computed from supplied files cannot establish
that they are the executing boot chain. The adapter supplies the bootstrap key
and cluster independently of the record.

The protected store owns the complete public record. Its owner holds an
exclusive installation and boot fence throughout `Session`, including the
borrowed `SelectedBoot` receipt. Independently executing writers must obey
that fence. Exact-byte compare/exchange also rejects a changed predecessor.
The store must resist rollback and unauthorized replacement or deletion.

`read_resolved` must settle or fence every uncertain earlier writer before
returning a state. `None` means authorized never-enrolled state. Missing,
unreadable, corrupt or erased installed state must return an error. Reopening
an interrupted operation requires this recovery boundary. Reading an ordinary
file again cannot supply it.

The caller explicitly chooses `Installed` or `Enrollment`. Installed mode
rejects absent state. Enrollment mode rejects existing state and requires an
explicit nonzero policy floor. The adapter separately authorizes enrollment.
No error changes modes or supplies a development key.

## Record

`CBINST01` is exactly 512 bytes. Integers are little endian. There is one
current format. An adapter reading serialized storage must reject every other
length before constructing the fixed-size `Record`.

| Offset | Bytes | Contents |
| --- | --- | --- |
| 0 | 8 | `CBINST01` |
| 8 | 8 | Nonzero installation revision |
| 16 | 32 | Digest of the complete preceding installation, zero only for revision 1 |
| 48 | 328 | Complete signed `CBTRUST1` policy |
| 376 | 32 | SHA-256 of the final signed loader |
| 408 | 32 | SHA-256 of its final enrolled configuration |
| 440 | 32 | SHA-256 of the kernel |
| 472 | 8 | Management presence, first byte 0 or 1, remaining bytes zero |
| 480 | 32 | SHA-256 of the sealed management resource, zero when absent |

`record_digest` hashes the complete record under the domain label
`Knytos complete boot installation v1` followed by a NUL byte. This public
identifier supplies no signature or installation authority. The store must
protect the entire record, including the artifact hashes. The signed policy
binds the cluster, bootstrap signer and role keys, including recipient identity.
The installation revision is independent of the signed policy revision.
A kernel or management update under the same policy still advances the
installation revision and predecessor. Updating the policy must satisfy the
existing direct-successor lineage check. Revision exhaustion rejects.

## Transaction and boot selection

1. Open a session against resolved protected state. Validate record grammar,
   bootstrap signature and cluster before preparing changes.
2. Prepare from authenticated immutable staged inputs. Verify policy lineage,
   reject empty artifacts and hash the complete selection. Retain the exact old
   record and proposed replacement in `PreparedInstallation`.
3. Consume that preparation in `commit`. Recheck its old record and policy
   against the receiving session, including its anchor, cluster and policy
   floor. This also rejects preparation imported from another enrollment context.
4. Ask the backend to compare/exchange the complete record. Only `Confirmed`
   advances the session. A definite `Rejected` result leaves old boot authority
   available. `Conflict` or `Uncertain` blocks selection and further updates in
   that session. There is no automatic commit replay or publication callback.
5. Select boot only by comparing all authenticated artifact bytes with the
   installed hashes. A match yields a `SelectedBoot` borrowing both the session
   and the artifact inputs. The adapter retains the fence through recipient
   acquisition and kernel authority publication. The shared core neither
   acquires keys nor publishes kernel authority.

Dropping preparation or the session performs no write, rollback, enrollment or
publication. The backend owner remains responsible for its fence and any
uncertain durable work. The core stores public fixed-size data and allocates
no storage. Its borrowed inputs must remain the same bytes actually used by
the boot chain and launch process.

## Qualification and next adapter

Host tests cover exact selection, resource replacement and removal, policy
rotation, stale preparations, definite rejection, both possible complete states
after uncertain commit, blocked replay, corrupt/missing state, foreign roots
and clusters, empty inputs and revision exhaustion. The in-memory backend is
a test fixture. It supplies no evidence of protected storage or power-loss
atomicity.

The next implementation is a platform adapter enforcing these contracts before
kernel authority selection. The x86 QEMU Secure Boot fixture is the first
integration target, followed by AArch64. It must protect both the complete
installed state and the decision about which executable verifier may run.
An older signed verifier must not bypass the installed-state check or acquire
the recipient key. Recipient release must bind to the installed selection.
Physical-platform qualification is separate.

Before enabling production, execute interrupted updates, competing installation,
whole-chain replay, management resource substitution under the same policy,
missing protected state and custody failure. Verify rejection before key release
or authority publication. Keep the broader [SEC-04 gates](bootstrap-trust-policy.md#protected-integration-still-required)
open until that adapter and its execution evidence exist.
