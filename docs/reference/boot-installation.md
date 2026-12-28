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

Selection compares every captured buffer with the installed record. A
`BootVolume` then builds one bounded 128 MiB FAT16 volume from the selected
buffers, borrowing the selection and its installation fence. Names, geometry
and directory count are fixed. Length and cluster bounds are checked before
fallible allocation. The builder does not parse a supplied filesystem.

| Child path | Source |
| --- | --- |
| `\LOADER.EFI` | Selected signed EFI application |
| `\limine.conf` | Selected configuration, with one fixed long-name entry |
| `\KERNEL.ELF` | Selected kernel |
| `\INSTALL.BIN` | Exact installed 512-byte record |
| `\POLICY.BIN` | Signed policy from that same record |
| `\MANAGE.BIN`, when present | Selected management resource |

A small local ABI wrapper registers that backing through the standard UEFI RAM
Disk Protocol, which the pinned UEFI crate does not wrap. The guard checks actual
filesystem presence after controller connection. Only `NOT_FOUND` from an
already-connected controller may be superseded by observed filesystem presence.
Other connection errors reject. The full child device path names this RAM disk.
`LoadImage` receives the checked loader buffer and firmware applies Secure Boot.
The guard admits EFI applications only. It retains the snapshot, session, TPM
owner and captured inputs through child use.

The snapshot isolates child reads from subsequent source-disk changes. Files
have read-only attributes, but trusted firmware exposes writable block access.
This supplies no hardware fence against compromised firmware or child code.
The 128 MiB snapshot and captured inputs are bounded UEFI allocations outside
kernel principal admission. Limine must finish reading before kernel transfer.
The kernel does not adopt this backing as a runtime capability or receive a
physical-release receipt.

The consuming sentinel requires its own device path to contain a RAM-disk node.
It reads every file from that device, validates record and signed policy against
the independent fixture anchor/cluster, and compares all artifact hashes again.
Present and absent management resources are covered. This qualifies captured
byte delivery through the firmware filesystem. It does not release a recipient
key or publish protected kernel authority.

The separate `limine-device` control remains a loader compatibility check
using a supplied development kernel. The captured-state kernel fixture below
qualifies authority preparation and publication instead.

## Native startup-scoped NV fence and PCR capture

`installation::tpm2::fence::PendingFence` owns one transport, the three exact
indices, its authorization borrow and attempted-lock phase. `acquire(self)`
validates every written, unlocked definition before any mutation, submits one
`NV_WriteLock` per index, then checks all three exact locked definitions and
recomputed SHA-256 Names. Written/unlocked attributes are `0x22044014` for the
counter and `0x22045004` for either slot; locked values add `0x800`. Persistent
counter/slot contents remain unchanged. `WRITE_STCLEAR` clears write exclusion
at startup, not stored data.

Acquisition returns either `FencedNv` or a complete terminal `FenceFailure`.
Attempt counts include the command whose response failed, since it may have
taken effect. Neither failure nor abandonment unlocks, closes the transport,
retries or chooses another reader. The retained transport has no extraction or
reacquisition API. A prelocked or mismatched initial profile rejects before
mutation. Locks are not released on ordinary owner destruction.

The installed store borrows the complete fence. Its qualification, counter,
slot or PCR observation errors block the parent against further transport use;
failed store construction cannot discard the fence and restart. Write and
increment methods reject without submitting a command. The explicit
`fenced-fixture` UEFI feature holds authorization, protocol and the full fence in
one terminal pre-boot frame through selection and child use. Any rejection
after acquisition terminates in that frame. There is no enclosing kernel lock
or IRQ guard. The separate [recipient fixture](boot-recipient-release.md) adds
signed release enrollment and native key use; the fenced fixture alone releases
no recipient.

`pcr_snapshot` accepts exactly one SHA-256 selection for PCRs 4 and 7, two
32-byte digests, the update counter and no trailing data. It exposes nothing
until the complete response is valid. These are **public observations**, not
an enrollment authority or an expected release policy. The guard captures them
after fence acquisition and before installed selection/child loading. A later
loader measurement can change PCR 4. Protected provisioning must bind release
to the correct phase and complete selected state rather than accept whatever
PCR values a running image reports.

The [native qualification](../reports/audits/2026-12-28-boot-fence.md) exercises
acquisition, selection, return cleanup, malformed state, authorization rejection
and explicit cross-profile rejection. An independently signed image with a
changed covered COFF timestamp supplies a firmware measurement control under
the same certificate policy. The campaign compares PCR 4 and PCR 7 observations;
it does not authenticate a physical TPM, reconstruct a complete event log or
release a key under those values. The default read-only fixture and explicit
fenced fixture never select one another on error.

```sh
python3 -B scripts/run-boot-guard-test.py --output target/boot-fence-run \
  --kernel target/x86_64-unknown-none-knytos/release/knytos \
  --cases fence-valid,fence-returning-child,fence-unsigned-child,fence-corrupt-record,fence-wrong-attributes,fence-unfenced-media,fence-wrong-authorization,fence-legacy-reader,fence-other-guard
```

The sentinel checks the captured kernel bytes; these cases do not execute that
kernel. The startup-scoped fence still permits separately authorized hierarchy
deletion/reset and does not settle concurrent installation or recovery across
restart. Protocol exclusivity supplies no physical TPM identity or protected
bus. ExitBootServices and kernel fence-owner transfer are not qualified by
these sentinel controls. Production recipient custody, measured-chain authorization, protected
enrollment, firmware rollback, AArch64 execution and physical qualification
remain separate acceptance gates. See [cleanup ownership](cleanup-recovery-details.md#captured-boot-preparation).

## Kernel captured-state adapter

`boot_handoff_test` is an x86 kernel test feature. It includes `kernel_tests`,
is exclusive with `boot_trust_test`, and rejects an embedded
`KNYTOS_MANAGEMENT_TLS_RESOURCE`. The latter remains the independent build-input
path for ordinary development images. There is no fallback between sources.
Production builds remain disabled.

The adapter receives three required Limine modules and one optional module.
The labels form one bounded grammar in `installation::handoff`. Unknown,
duplicate, missing, empty, oversized and incorrectly sized record inputs reject.
There are at most four modules. Loader, configuration and management limits
match the guard's file bounds. The kernel also requests its executable file
through Limine, checks its 64 MiB bound and uses those bytes for selection.

| Label | Captured file |
| --- | --- |
| `knytos.installation` | `INSTALL.BIN`, exactly 512 bytes |
| `knytos.loader` | `LOADER.EFI` |
| `knytos.configuration` | `limine.conf` |
| `knytos.management`, optional | `MANAGE.BIN` |

The kernel independently reads the TPM before accepting the delivered record.
It requires the exact locked public definitions/Names of the counter and both
slots, then reads counter/slots/counter through `FencedNv::installed_snapshot`.
`PendingFence::adopt_locked` verifies this existing state without replaying the
guard's write-lock commands. The module must equal the complete TPM-selected
record. Only that independently captured record enters the private, read-only
`CapturedRecord` adapter. Missing TPM state, an unlocked index or a different
record cannot fall back to module-only trust.

This remains a public fixture with compiled anchor, cluster, recipient and NV
authorization. ACPI and the guarded boot chain are trusted platform inputs; a
working MMIO transport does not authenticate a physical TPM, exclude hierarchy
administration/reset, authorize the measurement chain or provide key custody.

Before AP startup or platform artifact selection, the BSP opens that record
through the shared installed-state verifier and compares the entire selection
against loader, configuration, executable and optional management bytes.
When management is present, it verifies the signature/context and decrypts once
against this same policy and recipient. Rejection precedes artifact authority
selection. Absence is accepted only when the installed record also says absent.

The resulting `PreparedBootTrust` owns the recipient, prepared erasing
management profile and complete TPM transport/fence/snapshot. It also retains
the complete installation digest. The boot
slot captures that digest alongside the policy and its signed digest. Taking
the preparation leaves all selected identities intact. Publication must match
all of them: another installation under the same signed policy is insufficient.
The published `BootTrust` snapshot keeps the installation identity, and its
containing `InstalledTrust` retains the TPM owner for the kernel lifetime.

Scheduler-owned composition moves the profile out of that same preparation,
without decrypting or selecting another source. Publication rejects a still-held
profile before taking the policy lock, preventing secret field disposal there.
A publication rejection restores the profile to the returned preparation without
allocation. Successful publication transfers the profile to the existing
management launch path. Module backing stays inherited and outside
`MEMMAP_USABLE`; none is adopted as a runtime capability or freed by this adapter.

Native controls reject missing/changed installation identity under the same
policy and confirm that exact identity publishes. A present-profile control
submits an unstarted publication rejection and checks the same profile pointer,
length, installation identity and TPM owner survive before the legitimate transfer. These
qualify this boot path only. Forced termination, wider caller/IRQ/destructor
contexts and physical erasure remain open.

Run the complete kernel handoff campaign with a new output directory.

```sh
python3 -B scripts/run-boot-handoff-test.py --output target/boot-handoff
```

The runner builds test-mode x86 services, signs a private copy under the public
fixture artifact root, builds the `acpi,boot_handoff_test` release kernel, checks
native assembly permissions and creates disposable P-384 management credentials.
It invokes the guard campaign in the same process, retaining temporary inputs
through confirmed guest/container disposal. Each registered case has a fixed
180-second deadline. Positive results require a native locked-TPM snapshot,
full selection, artifact authority, profile-owner
rejection when present, resource consumption and policy publication in order,
followed by the deferred scoped installation-identity controls. Negative results require an exact kernel diagnostic before any artifact
selection or policy publication. The [kernel TPM qualification](../reports/audits/2026-12-28-kernel-tpm.md)
retains the current captures and separate initial failure. The
[earlier handoff qualification](../reports/audits/2026-12-27-boot-handoff.md)
preserves its original scope. Network TLS,
security time, rotation, custody and physical-platform gates are unchanged.

### Native TPM transport profiles

`installation::tpm2::SubmitCommand` is shared by the NV, fence and recipient
policy layers. Transport selection follows validated platform discovery, rather
than CPU architecture or a fixed-address fallback. Both FIFO and CRB are required
targets. The current kernel adapter is an explicitly selected x86 CRB fixture;
it does not claim AArch64 or general TPM support.

| Platform/interface | Current boundary |
| --- | --- |
| x86 QEMU q35, direct CRB | Kernel fixture requires exactly one checksum-valid revision-4, 76-byte client TPM2 ACPI table, start method 7 and a page-aligned control-area base. |
| x86 TIS/FIFO | Shared FIFO engine qualified with host-driven QEMU MMIO. ACPI namespace/resource discovery and kernel integration remain open; the existing CRB fixture deliberately rejects TIS. |
| AArch64 QEMU `virt`, `tpm-tis-device` | Shared FIFO engine and bounded FDT translation qualified with host-driven QEMU MMIO. Guest CPUs are paused; native kernel discovery/mapping/barriers/clock integration remains open. |
| AArch64 SBSA, direct CRB | Required target alongside FIFO. Needs Arm mapping, barriers, clock and firmware/start-method qualification; not qualified by x86 results. Firmware-mediated CRB needs its own invocation contract. |

QEMU documents the [Arm sysbus FIFO interface](https://www.qemu.org/docs/master/specs/tpm.html).
[SBSA 7.2 §1.7.10](https://documentation-service.arm.com/static/6728dba3c7fc0d1f211d841f)
recommends FIFO for directly accessible discrete TPMs and describes the fixed
buffer-address limitation of CRB chips. SBSA does not imply that every Arm
platform exposes direct CRB. Reject unsupported discovery/start methods instead
of driving another interface or reusing an address after validation fails.

General discovery is a separate architecture gap: the kernel AML namespace and
operational device-tree environment are unfinished, despite working static ACPI
table readers. See [platform discovery boundaries](platform-discovery.md) for
the remaining GIC/MSI assumptions, required-resource validation and work order.

### FIFO command ownership and QEMU device qualification

`installation::tpm2::fifo::Fifo` uses the shared `mmio::Registers` boundary.
It requires the TPM 2 FIFO interface/version/capabilities and family, captures
the interface/capability/vendor-device profile, and retains locality zero.
The caller supplies one exclusively owned page, device ordering and a monotonic
clock. FIFO exposes no START bit that distinguishes idle from execution before
a response is ready. `claim_quiescent` is therefore an unsafe platform boundary:
the caller must prove a completed reset or quiescent transport handover. Neither
an address nor status observation supplies that proof. Claiming may request
locality but never seize it, change interfaces or abort another owner's work.

One command uses one absolute two-second deadline and one shared 20-million-
observation ceiling across preparation, every transmit/receive burst and final
acknowledgement. No TPM IRQ/readiness producer is installed by this engine;
its platform adapter must preserve caller IRQ state and leave enclosing guards.
Status validity gates Expect/DataAvail; CommandReady and burst count have their
own meanings. The final command byte is sent separately and Expect must clear
before one GO write. Responses stay in a zeroizing 1024-byte arena until exact
tag/length, complete drain, profile/locality checks and CommandReady
acknowledgement all succeed. Ready may legally advertise Expect before the first
command byte. Output is unchanged on any error.

The complete owner records Claiming, Idle, Preparing, Receiving, Executing,
Draining or Acknowledging, including attempted byte progress. Errors block
transport reentry and retain mapping/locality/device state. No timeout or
destructor writes CommandReady, responseRetry, cancel, reset, locality release or
padding bytes. Only confirmed complete response drain permits the explicit final
CommandReady acknowledgement. Draining/acknowledgement proves protocol completion,
not physical erasure of a TPM's internal response storage. No CPU backing is
adopted or refunded by this transport.

The allocation-free FDT parser accepts a bounded version-17 blob, root cells
2/2, and one enabled `tcg,tpm-tis-mmio` device. It accepts either a direct-root
resource or one enabled simple-bus with cells 1/1 and one checked 1/2/1 `ranges`
translation. The complete 0x5000 span must fit the translated physical window;
only locality zero is accessed. Unsupported/deeper translations, duplicate
critical properties/devices, disabled ancestors and malformed layout reject.
Limits are 1 MiB, depth 32, 1024 nodes and 8192 properties. It is not a general
kernel FDT backend or an authenticity check on a host-supplied tree.

```sh
python3 -B scripts/run-tpm-fifo-test.py --output target/tpm-fifo
```

This runner owns network-isolated QEMU/swtpm containers and private provisioning
inputs. Guest CPUs stay paused and no guest firmware executes. Host Rust uses
QEMU's qtest socket to exercise the real FIFO device: Arm valid authorization,
Arm wrong authorization and x86 valid authorization. The Arm case consumes its
captured DTB and validates the actual simple-bus translation; x86 uses explicit
fixture geometry, not ACPI discovery. The engine submits Startup once after the
fixture's exclusive reset, then acquires NV locks, reads the complete snapshot
and observes zero, unmeasured PCRs. This qualifies neither measured boot nor
kernel/Arm instruction-level barriers. Every case has a 120-second host test
deadline; software TPM startup/socket readiness has separate bounded probes.
Passing requires exact verdicts and confirmed process/container disposal.
See the [FIFO checkpoint](../reports/audits/2026-12-28-tpm-fifo.md).

### CRB command ownership

The CRB engine owns locality zero and one mapped 4 KiB page. Both advertised
buffers must remain wholly inside that page, above the register area, with at
least the shared 1024-byte response capacity. It never follows an external
command/response address, changes the buffer pointers, resets the TPM or retries
an accepted command. It rechecks the captured profile before submission and
after completion, validates the complete response length/tag, and erases used
device buffers before copying a successful response into the caller's arena.

The BSP reserves a fresh supervisor/NX/uncached kernel MMIO mapping and releases
the address-space guard before hardware access. The caller has interrupts masked,
no enclosing kernel guard, and no APs or services running. No TPM IRQ/readiness
producer is installed at this phase: locality acquisition and each command use
bounded status polling with one absolute two-second TSC deadline and a
20-million-observation ceiling for a stalled clock. This is a terminal fixture
policy, not event-driven readiness or a general TPM latency guarantee.
Timeout, malformed completion, changed buffers or abandonment retains the engine,
locality, mapping and original kernel page-table backing without cancellation,
scrubbing an in-flight buffer, unmapping or replay. `CrbFailure` has no extraction
or retry API. Later calls on a failed live engine reject without MMIO. The global
kernel address space owns the fresh leaf and any intermediate tables for its
lifetime; this adapter adopts no CPU data frame and issues no release/refund.

Measured boot and custody are separate gates. `limine-measured.conf` enables
configuration/kernel measurements in PCRs 8/9. The current recipient fixture
uses separately enrolled PCRs 4/7 and complete installed state; it does not yet
qualify a kernel-side release phase including the executed kernel/configuration.
Production should keep encrypted resources and public enrollment on the object
store, with each node's recipient secret sealed by its enrolled TPM or operations
performed by an appropriate non-exportable TPM key. A released secret still needs
owned RAM lifetime and erasure. Approved measurements, TPM identity, installation
rollback, hierarchy/reset/recovery and protected release must all be qualified
before `KNYTOS_TRUST_MODE=production` can be enabled.

### Return and teardown

Firmware automatically unloads a returning EFI application. The guard observes
its exact loaded-image handle after `StartImage`. If rejected startup left an
image present, it makes one explicit unload attempt. Unexpected observation or
unload error terminates in that frame with the full graph and boot fence live.

Snapshot teardown disconnects filesystem drivers and unregisters the exact RAM
disk once. It copies the complete path before firmware invalidates its original.
Postcondition lookups must report `NOT_FOUND` for both block I/O and filesystem
before backing is freed. Other errors and remaining handles retain the complete
owner and terminate. The returned error owner is fenced against replay.
Abandonment retains backing and protocol ownership without entering firmware.
This pre-boot context has no enclosing kernel lock or IRQ mask. Firmware
callbacks, forced interruption and physical behavior remain unqualified.

Rejection and any child return terminate through firmware shutdown, with a
terminal spin if shutdown returns. Returning-sentinel and unsigned-child controls
require confirmed snapshot retirement before the terminal marker.

The default disposable Secure Boot database authorizes the test signing
certificate. The explicit image-policy controls below replace that authority
with selected executable identities. Production still needs an independently
enforced verifier selection, entry ordering and recipient-release policy.
Public fixture keys, read/write authorization and software-TPM state supply
none of that custody.

### Firmware image authorization

`scripts/boot-image-policy.py` constructs a disposable OVMF variable image whose
`db` contains only the current guard and child loader's SHA-256 Authenticode
identities. It removes the inherited certificate database, retains independent
PK/KEK administration, checks the complete resulting signature-list grammar and
exact identity set, and publishes the candidate only after readback validation.
The pinned `osslsigncode` computes and verifies each image digest; the runner
does not implement PE hashing. Existing certificate-mode cases remain explicit
controls, never an error fallback for image-policy enrollment.

UEFI authorizes an image through either an enrolled image hash or a certificate.
Its PE/COFF digest excludes the checksum, certificate-table directory and
certificate table. Thus the same executable identity can be authorized when
unsigned or signed by another certificate. This is intentional and qualified
for both guard and child. The installation record independently binds the
child's entire file bytes. See the
[UEFI image-validation rules](https://uefi.org/specs/UEFI/2.10_A/32_Secure_Boot_and_Driver_Signing.html).

The native controls reject a historical guard and distinct, correctly signed
guard/child identities under image policy. Certificate-policy controls execute
the same images. Alternate images change a covered COFF timestamp before signing;
they do not simulate a different security implementation. The historical guard
uses the source and dependencies from `ff661e92`, built by the isolated
`scripts/build-retired-boot-guard.py`. Its certificate control omits the TPM and
requires that guard's own `TpmUnavailable` rejection, proving entry without
depending on its earlier child-loading behavior.

**Image authorization does not enforce invocation order.** A child enrolled in
`db` can be started directly by firmware. The direct-child control demonstrates
that entry without the guard; the sentinel then rejects its non-RAM-disk origin.
That origin discriminator alone does not authenticate a parent or settle a
malicious privileged loader. Production must bind recipient release and kernel
authority to an authenticated complete chain/selection. It must also protect
firmware-variable updates and rollback, independently of TPM NV counters.
Updating these two stores is not an implemented atomic installation transaction.
Restoring host-owned OVMF variables or software-TPM state remains outside this
fixture's protection. SEC-04 stays partial.

Build the historical control into a new output directory, then run all twelve
image/certificate controls with Docker available:

```sh
python3 -B scripts/build-retired-boot-guard.py --output target/retired-guard
python3 -B scripts/run-boot-guard-test.py --output target/boot-image-run \
  --kernel target/x86_64-unknown-none-knytos/release/knytos \
  --retired-guard target/retired-guard/target/x86_64-unknown-uefi/debug/knytos-boot-guard.efi \
  --cases image-current,image-other-guard,certificate-other-guard,image-retired-guard,certificate-retired-guard,image-other-child,certificate-other-child,image-unsigned-current,image-foreign-current,image-unsigned-child,image-foreign-child,image-direct-child
```

The kernel input is retained and hash-checked by the sentinel; these cases do
not execute it. Use the separate captured-state campaign for kernel authority
publication. The [image-policy qualification](../reports/audits/2026-12-27-boot-image-policy.md)
records artifacts, firmware, diagnostic ordering and remaining limits.

### Running native qualification

Prepare repository-local signing tools with
`scripts/prepare-secure-boot-tools.sh` and install the pinned toolchain's
`x86_64-unknown-uefi` target. Docker supplies Linux QEMU, OVMF, swtpm and TPM tools.
The kernel argument is a nonempty development ELF of at most 64 MiB. Sentinel
cases verify its bytes; `limine-device` executes it only as a compatibility
control. The current release kernel fits. The debug kernel may exceed that bound.
The output directory must be new. Its `limine-device` compatibility case needs
an ordinary development kernel built without either signed-policy test feature.
A cached `release/knytos` can instead be a test image; do not infer mode from
its filename. The dedicated kernel-handoff runner builds its required mode.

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

The [snapshot qualification](../reports/audits/2026-12-27-boot-volume.md) records
artifact identities, guest captures and separate preliminary failures. The
[initial reader qualification](../reports/audits/2026-12-27-boot-guard.md) retains
its earlier sentinel-only scope. Both UEFI
targets compile and pass strict Clippy. Execution coverage is x86 only.
AArch64 firmware execution, physical-platform identity, writer exclusion,
interrupted native installation and custody remain unqualified. The pinned
x86 UEFI build also emits dependency future-compatibility diagnostics about SSE
target features. Its successful current-toolchain run does not resolve them.

## Host recipient release and boot-time write fence

`scripts/run-boot-recipient-tpm-test.py` qualifies one host software-TPM release
policy with a fresh random recipient. It seals that key into a policy-only
`fixedtpm|fixedparent` object. Password authorization is excluded explicitly and
tested. The signed fixture policy binds the recipient's public key; the released
key must authenticate the exact installed encrypted P-384 management resource.
Fixture roots remain public. No production mode is enabled.

The ordered policy requires SHA-256 PCRs 4 and 7, counter value 2, the entire
512-byte installation record at the selected slot's offset 8, and command code
`TPM2_CC_Unseal`. Sixteen ordered 32-byte `PolicyNV` operands cover the complete
record without gaps or truncation. Expected bytes come from the captured
enrollment, rather than a later caller-selected state. The PCR values are
**injected host fixtures**, not measured native firmware execution or a qualified
event-log reconstruction. They demonstrate TPM enforcement, not entry provenance.

`PolicyNV` evaluates its predicate when that policy command runs; it is not a
continuous writer fence. This fixture defines every participating index with
`write_stclear`, locks the counter and both slots once, then confirms locked
metadata and rereads the captured counter/selected slot before creating or
satisfying release policy. Counter increments and both slot writes must reject
with `TPM_RC_NV_LOCKED`, including after the full policy has been evaluated.
The rejected writes leave a valid release possible. In contrast, a PCR change
after `PolicyPCR` must make the subsequent `Unseal` reject `TPM_RC_PCR_CHANGED`.
The separate controls distinguish these two boundaries.

Written, locked attributes are exactly `0x22044814` for the counter and
`0x22045804` for either slot. The explicit native fenced fixture now acquires
this same profile; the default native read-only fixture does not accept it.
The host recipient policy still uses synthetic expected PCR values, with no
native release-policy fallback. A production adapter must capture protected
enrollment, settle competing writers, acquire and verify the whole fence, and
bind the locked public names/state through release. Any uncertain acquisition
must terminate with the complete owner retained. A failed command does not
authorize another mutation attempt.

The lock is scoped to the TPM startup lifecycle; it is not permanent
installation or rollback protection across reboot. It does not prevent an
authorized hierarchy operation from deleting an index. Host/operator hierarchy
control, TPM replacement, reset/restart and recovery remain unqualified. Policy
sessions here use the software TPM transport without a qualified authenticated
or parameter-encrypted physical channel. The fixture's trusted provisioning
process initially holds plaintext key files; temporary disposal is not a claim
of physical-media or Python heap erasure. Secret inputs, released keys, private
TPM blobs and emulator state are excluded from evidence.

```sh
python3 -B scripts/run-boot-recipient-tpm-test.py --output target/boot-recipient-run
```

The [recipient qualification record](../reports/audits/2026-12-27-boot-recipient.md)
retains the passing controls separately from a preliminary `tpm2_policynv`
process crash with an oversized 512-byte operand. Bounded operands avoid that
input; neither the crash's cause nor general tool robustness is qualified.
The separate [native recipient fixture](boot-recipient-release.md) now qualifies
release and local management authentication using separately signed expected
PCR values. Protected kernel consumption, installation,
platform/TPM authentication and AArch64/physical qualification remain open.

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

The next work must add native FIFO kernel integration and Arm CRB discovery/transport qualification, bind
kernel-side release to approved measurements at the actual executed phase,
independently enforce the selected verifier and recipient custody, and qualify
writer exclusion/recovery. The complete path must execute on AArch64. Kernel
consumption is implemented only in the public fixture. It must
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
