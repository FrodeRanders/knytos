# Complete boot installation

`knytos_launch::trust::installation` implements the shared transaction core
for one complete boot selection. It binds the signed policy and exact loader,
configuration, kernel and optional management resource. The `nv::NvStore`
adapter implements `ProtectedStore` using two protected
NV slots and a separate monotonic counter. A disposable host transport runs
against a software TPM through `tpm2-tools`. A separate public UEFI fixture
reads those indices through native TCG2 and loads its checked EFI buffer under
Secure Boot. Complete Knytos boot integration, verifier rollback protection and
recipient custody remain open. Production remains disabled.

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

## NV slot and counter adapter

The [TPM architecture specification](https://trustedcomputinggroup.org/wp-content/uploads/TPM-2.0-1.83-Part-1-Architecture.pdf#page=273)
permits loss of an NV index's integrity if power fails during its write.
`WRITEALL` constrains the command length. It cannot supply an atomic
installation record across power loss.

`nv::NvStore` uses two 552-byte ordinary NV indices and an independently
protected monotonic counter. Each slot contains an eight-byte big-endian
counter value, the 512-byte installation record and SHA-256 over those
first 520 bytes. The checksum detects damaged slot contents. NV authorization
and platform policy protect the state against unauthorized modification.
The TPM counter is separate from the record's installation revision.

The adapter reads the counter, both slots and the counter again. Exactly
one complete slot must match the stable counter. It rejects duplicate active
slots and never substitutes an older slot for an invalid current one.
Only explicit enrollment can return absent state, and only when both slots
are blank and the counter equals the value captured during provisioning.
Missing indices and dirty initial state reject.

A commit follows this order.

1. Recheck the exact old record and counter.
2. Write the inactive slot tagged with the next counter.
3. Read back the complete slot and confirm that the counter is unchanged.
4. Submit one counter increment.
5. Recheck the counter and selected record before returning `Confirmed`.

The active slot is never overwritten during staging. Every command error
blocks this adapter instance. Reopening requires a new transport owner
that settles or fences previous commands. A completed slot write without
a counter increment leaves old authority selected. A completed increment
selects the new slot. Damaged counter or selected-slot state causes refusal
to read. No failed read authorizes resetting the indices or enrollment.
Interrupted first enrollment can leave dirty staging without a committed
record. That state requires authorized recovery.

`NvAccess::qualify` must verify the exact index types, sizes, persistence
and access/deletion policy. The concrete host fixture checks SHA-256 as the NV name algorithm, exact
attribute masks and sizes, including `WRITEALL` on slot indices
and the counter type. It rejects weaker or missing definitions. Production
needs protected authorization and a writer fence across every installation
and boot consumer. A process-local lock alone cannot fence an independently
privileged firmware or kernel writer. The native adapter must also bind
the transport to the enrolled TPM through its authenticated platform context.
Matching index metadata at an arbitrary endpoint cannot establish that identity.

## Native read-only UEFI guard

`installation::tpm2::ReadOnlyNv` implements bounded `NV_ReadPublic` and
password-authorized `NV_Read` over an owned `SubmitCommand` transport. It checks
exact response tags, lengths, parameter and authorization areas, index identities,
SHA-256 Names and public definitions. No output is exposed before complete
validation. Command and response arenas erase on exit. Each command is submitted
once. Write and increment methods reject without transport access. This reader
cannot perform enrollment, installation or recovery.

`tools/boot-guard` requires the explicit `public-fixture` feature. Its UEFI
transport owns an exclusively opened TCG2 protocol from the pinned `uefi` crate.
It checks protocol presence and command/response capacities, opens installed
state and validates the signed policy against its compiled public bootstrap
and cluster fixture identities. Index authorization is also a public fixture.
The protocol handle remains exclusively opened through selection. This cannot
fence independently privileged TPM writers or authenticate a physical TPM.

The guard reads these files from its own image's filesystem into separately
owned bounded buffers. It rejects empty, short, growing, oversized or nonregular
files. Only `NOT_FOUND` permits absent optional management input.

| File | Maximum bytes |
| --- | --- |
| `\knytos\LOADER.EFI` | 8 MiB |
| `\knytos\limine.conf` | 64 KiB |
| `\knytos\kernel.elf` | 64 MiB |
| `\knytos\management.bin`, optional | 128 KiB |

Selection compares every captured buffer with the installed record. The guard
calls UEFI `LoadImage` with the selected loader buffer and a full device path.
The firmware copies those checked executable bytes and applies Secure Boot
image verification. The path supplies device context. The guard does not reopen
it for executable bytes. It retains the policy session, TPM owner and captured
inputs through the child lifetime. A returning child is unloaded with one
consuming attempt. Rejection, load/start failure and any child return terminate
through firmware shutdown, with a terminal spin if shutdown returns.

The qualified child is a tiny signed UEFI sentinel. The supplied kernel ELF,
configuration and management bytes are hashed inputs only. They are not passed
to the child through an immutable boot handoff, and the sentinel never enters
Knytos or releases a recipient key. A future real loader could reopen those
paths and observe changed bytes. The current guard therefore does not qualify
complete executable boot enforcement. That integration must deliver the exact
captured buffers or otherwise enforce immutable consumption of all selected
inputs through kernel authority publication.

The disposable Secure Boot database authorizes the test signing certificate.
It does not pin one guard revision or prevent an older signed verifier from
running. Production needs an independently enforced verifier selection and
recipient-release policy. Public fixture keys, read/write authorization and
software-TPM state supply none of that custody.

### Running native qualification

Prepare repository-local signing tools with
`scripts/prepare-secure-boot-tools.sh` and install the pinned toolchain's
`x86_64-unknown-uefi` target. Docker supplies Linux QEMU, OVMF, swtpm and TPM tools.
The kernel argument is a nonempty ELF of at most 64 MiB used only as a hashed
input. The current release kernel fits. The debug kernel may exceed that bound.
The output directory must be new.

```sh
python3 -B scripts/run-boot-guard-test.py \
  --kernel target/x86_64-unknown-none-knytos/release/knytos \
  --output target/boot-guard-native
```

The runner builds the guard with the pinned toolchain and locked offline graph,
creates disposable firmware authorities, signs the final guard and sentinel,
and generates the record from those final files. Each case has a fresh software
TPM and firmware-variable copy. Provisioning checks the initial counter before
committing the fixture selection. Runtime guest commands are read-only.
The fixed case deadline is 60 seconds. Silence, unrelated panic, wrong rejection
reason and child execution in a rejected case fail the result. The host owns the
unique network-isolated container through confirmed removal, including creation
or execution failure. The worker reaps its own QEMU and TPM processes. Private
keys, authorization files and emulator state are removed with their owners.

The [native qualification](../reports/audits/2026-12-27-boot-guard.md) records
artifact identities, guest captures and separate preliminary failures. Both UEFI
targets compile and pass strict Clippy. Execution coverage is x86 only.
AArch64 firmware execution, physical-platform identity, writer exclusion,
interrupted native installation and custody remain unqualified. The pinned
x86 UEFI build also emits dependency future-compatibility diagnostics about SSE
target features. Its successful current-toolchain run does not resolve them.

## Qualification and native integration

Host tests cover exact selection, resource replacement and removal, policy
rotation, stale preparations, definite rejection, both possible complete states
after uncertain commit, blocked replay, corrupt/missing state, foreign roots
and clusters, empty inputs and revision exhaustion. The in-memory controls
inject failures before and after each NV command,
corrupt selected and inactive slots, replay old slot contents against a
newer counter, and check blocked replay and counter exhaustion.

The software-TPM campaign exercises real NV writes, readback, counter
increments, authorization rejection and emulator restart. Two controls inject
an error after a completed slot write or increment. They demonstrate recovery
from uncertain observation. They do not simulate arbitrary physical power loss.
Executable inputs in this host campaign are byte-string fixtures. It does
not execute an authenticated boot chain.

The [qualification record](../reports/audits/evidence/2026-12-27-boot-installation-nv/qualification.json)
retains the qualified capture and separate preliminaries. A preliminary direct
public-metadata lookup on a missing index returned abnormal status 139 alongside
a TPM handle error. Its cause remains unqualified. The host transport now
checks handle inventory before that lookup. Every command error still rejects.

Run the campaign with Docker available. Its output directory must be new.

```sh
python3 -B scripts/run-boot-installation-tpm-test.py --output target/boot-installation-tpm-run
```

The runner creates a network-isolated container, disposable index and owner
authorization files, and one exclusive host lock. It records source hashes,
image identity, TPM public metadata, package versions and the test result.
It terminates its test process group on timeout and attempts container
removal even if creation did not return successfully. Unconfirmed disposal
fails the campaign. Private inputs belong to its temporary-directory owner. The fixture cannot protect against a host
operator restoring the emulator's entire private state.

The next implementation must connect the native guard to an immutable complete
Knytos boot handoff and recipient custody, then execute it on AArch64. It must
protect both installed state and the decision about which executable verifier
may run.
An older signed verifier must not bypass the installed-state check or acquire
the recipient key. Recipient release must bind to the installed selection.
Physical-platform qualification is separate.

Before enabling production, execute interrupted updates, competing installation,
whole-chain replay, management resource substitution under the same policy,
missing protected state and custody failure. Verify rejection before key release
or authority publication. Keep the broader [SEC-04 gates](bootstrap-trust-policy.md#protected-integration-still-required)
open until that adapter and its execution evidence exist.
