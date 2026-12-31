# Security engineering lessons

This guide captures reusable knowledge from Knytos' security work. Read it
when designing or reviewing a resource operation, a service reactor or a trust
boundary. The [subsystem contributor contracts](../reference/contributor-contracts.md)
carry the detailed implementation requirements. The
[security ledger](../reference/security-remediation.md) tracks unfinished work, while
[dated reports](../reports/README.md) retain particular experiments and incidents.

## Plan and validate a batch

Use the [current closure plan](../reference/security-closure-plan.md) to select
a finite scope and exit criteria. Group related small changes that share an
ownership invariant and validation matrix, but retain reviewable commits. Run
focused checks during development and one full required campaign against the
final batch sources. Repeat broader testing when a change or unresolved failure
justifies it. Authority publication, physical release and recovery changes need
their own explicit review boundaries even within a larger work package.

Report accepted criteria, gates, remaining packages and unresolved failures.
Passing test counts and source matches do not measure readiness. Compiler and
source inventories identify review candidates, so trace actual callers, captured
sponsorship, allocated capacity and destruction before calling a site a bypass.
Preserve existing qualified owners and justified exclusions. Changed scope and
failed campaigns must remain explicit, so do not extend deadlines after observing
a failure simply to obtain a passing repeat.

## Own the complete operation

Bootstrap authentication must be available before the resource it discovers.
An interpreter needed to find the TPM cannot depend on a key selected from that
TPM, an encrypted service image or the ordinary storage/service graph. The
[restricted AML design](../architecture/acpi-bootstrap.md) separates authenticated
public execution from later custody. A closed C import inventory and compiler
stack records are useful integration gates; they do not prove callback behavior,
peak stack bounds or native isolation.
The [callback candidate](../../tools/aml-native/adapter.md) keeps arena and
metadata in one private image, and retains them after failure. Charge the whole
image at launch: an internal heap budget omits fixed bookkeeping and stacks.
Private zero counters and host process exit cannot replace exact-domain
retirement or borrowed-memory completion.

A capability handle, a backing allocation and a root lease each protect different
things. A safe multi-step operation owns all of them together, including temporary
metadata, authority reservations, borrowed memory and its current phase. Keep
that ownership through every fallible call and publication boundary.

For example, cancelling an IPC loan must retain both exact roots, reply/call
authority and the revocation pin until cleanup is confirmed. Saving the memory
object ID and retaining its frames cannot reconstruct that transaction later.
Make transfer and finalization consume the actual Rust owner. Return that owner
on rejection when its contract supports continuation.

Construct a lease only after its acquisition succeeds. Eager optional helpers
such as `condition.then_some(Lease)` construct and drop the value even when the
condition is false; a rejecting path can therefore release another holder's
live claim. Use a conditional or lazy success mapping after the atomic claim,
and test rejection while the original holder remains live.

Use `knytos_rt::owned` and protocol-specific owners in userspace. Local infallible
cleanup can use ordinary RAII. Fallible remote close needs a consuming explicit
operation and its documented fallback. Kernel owners used beneath unknown locks
often retain all fields on abandonment, and that policy must be explicit. Merely
forgetting a resource does not provide recovery.

Read [userspace ownership](resource-ownership.md),
[cleanup composition](../reference/cleanup-recovery.md#composition-order) and
the [transfer owner](../../crates/catten/src/memory/object/transfer.rs).

## Admit storage before publication

Use a shared allocation adapter when several vector families need the same byte
accounting. `klib::admission::ByteAllocator` reserves the full growth candidate
before allocation while the old buffer remains charged, then refunds only after
deallocation. Allocator clones retain captured class without reserving again, while
the vector owns its allocation. Keep sponsorship selection and safe element
cleanup with the complete subsystem operation. Shared accounting cannot qualify
an active parent's destructor under an unknown guard. A migrated buffer family
can supply a typed `ByteSponsor` that captures its verified principal before
allocation. Both admission stages precede allocation, and allocator clones preserve
the sponsor and actual deallocation precedes both refunds. Family-only default
allocators do not acquire principal coverage automatically. Use the existing
boot-lifetime principal record rather than adding a second identity registry.
For a fixed buffer whose existing typed owner controls physical completion, pair
`ByteCharge` with that buffer inside the same inert owner. Release it only after
buffer deallocation, and reject an allocator adapter that returns unadmitted capacity.
Sharing the byte mechanics need not replace that owner or its completion proof.
For shared fixed accounts, pass a captured `SponsoredAllocator` into the existing
`ChargedAllocator` so both payload and private-holder layouts are funded at their
actual allocation boundary. Preserve the typed family reservation until both are
freed, and keep weak/allocator clones on that same original policy. This avoids
replicating private Arc layout formulas or adding a second ownership controller.

For prepared map nodes, the existing retirement collection already retains the
charge outside node deallocation. Supply a captured `ByteSponsor` to its typed
`NodeCharge` to share family/principal reserve and rollback without duplicating
a node owner. Keep recipient storage sponsorship separate from logical grantor
charges and keep actual deallocation before either refund. Default unsponsored
families do not gain principal coverage merely by sharing that implementation.
An accepted token's allocator can retain the original sponsor even when its
vector is empty. Copy that captured policy for later metadata; do not charge a
server or cleanup worker merely because it observes the claim.

An inert child receipt does not make its parent inert: a vector still frees its
allocation, a transfer may restore escrow, and a notification batch may destroy
entries. Keep the complete operation in one retaining owner, including pending
notifications, then explicitly finish children and buffers before root completion.
Admission for later cleanup must preserve accepted work on rejection. More byte
headroom reduces denials, but it cannot replace an earlier reservation when teardown
progress must be guaranteed under saturation.

Count limits do not make an infallible map insertion safe under heap exhaustion.
Prepare fallible payload storage, authority and retirement metadata before
changing public state. Under serialization, revalidate the captured identity and
relink already prepared nodes. Carry losing preparation out of the guard for
explicit disposal.

IPC illustrates the composition requirement: publishing a moved memory capability
before admitting its call record creates an ownership gap on the second failure.
Admit both, commit them together and keep delivery hidden until receive or first
reply observation. A readiness notification does not publish the attachment.

Budget the actual allocation lifetime, including weak references, unused
candidates and detached or quarantined storage. Growing shared metadata needs
allowance for both complete old and candidate backing until the old allocation
is actually freed. Prepare replacements outside publication guards, preserve
exact slot/generation state during the ownership move, and carry empty old
buffers out for deallocation. A bounded copy still needs its own IRQ-latency
qualification, because absence of allocator calls alone does not prove progress. Deallocate before refunding its
charge. Moving an object, retiring its sponsor or reusing an ASID must not make
live backing free in the accounts. Keep the original trusted/ordinary class.

Notification boundaries use `ObserverRef`/`ObserverWeak`, with dispatch retaining
a strong owner while borrowing `notify(&self)`. Keep observer admission through
final weak release, because a field-owned charge would end at payload destruction while
its Arc backing could still exist. Admit actual allocation layout, including
control/alignment storage, and keep nested captures under their own owners.
See [observer ownership](../reference/observer-ownership.md).

Keep resource-specific custody, captured sponsorship and completion proofs in
their typed owners. Share checked counters, layout admission, allocation custody
and deallocation-before-refund mechanics. A common administration view should
identify each pool's units and lifetime, distinguish logical resource counts from
backing bytes, and expose original ordinary/trusted usage without granting cleanup
authority. Consolidate recurring policy wrappers as a discrete change, and preserve
the local capture, transfer and release contracts while sharing their mechanics.

Read [capability admission](../reference/capability-admission.md),
[IPC record budgets](../reference/ipc-record-budgets.md),
[completion node backing](../reference/completion-node-admission.md),
[device node backing](../reference/device-node-admission.md),
[principal backing](../reference/principal-backing-admission.md) and
[resource policy](../reference/resource-policy.md).

## Capture identity and authority together

Reusable ASIDs, TIDs and capability numbers identify slots. Capture the generation
and retain its owner before leaving the registry that established the identity.
A reply/cancellation claim also has an epoch: rollback and a later claim on the
same token are separate episodes.

For example, a late transfer cancellation must touch only its captured source, because
looking up the same ASID/capability pair can find a successor. Authorize from the
authenticated IPC envelope or verified signed descriptor. Names, role strings,
discovered MACs and third-party lookups cannot supply retirement authority or
platform admission privileges.

Read [live root operations](../reference/live-address-space-operations.md),
[IPC receive](../reference/ipc-receive.md),
[scoped deployment](../reference/scoped-deployment-launch.md) and
[execution targets](../reference/execution-targets.md).

## Separate waiting from completion and replay

Carry one monotonic deadline from preparation through observation. After preparing
watchdog/subscription storage, recompute the remaining budget. Unrelated wakes,
new reactor phases and routing results must not restart it.

At expiry, recheck the actual producer state through the retained owner before
classifying a timeout. Completion can arrive while the clock is being read.
Keep that final observation and its failure diagnostic together, because a separate
later sample can describe a different state.

| Observation | Required treatment |
| --- | --- |
| Submission rejected before acceptance | Follow the typed unstarted-rejection contract, and retain or explicitly cancel the original preparation. |
| Accepted operation reaches its deadline | Retain accepted work and every borrow through checked cancellation or completion. Its outcome can remain uncertain. |
| Waiter/watchdog admission rejected | Preserve a distinct error and the pending owner. It establishes neither expiry nor terminal completion. |
| Readiness or CQ notification arrives | Recheck the exact current owner and observe its result before adopting returned resources. |
| Positive output prefix confirmed | Advance that prefix using the same output owner, and retain the unsent remainder. |

An accepted mutation may commit after its observer times out or its credential
expires. A second submission can duplicate it. Retry needs an explicit protocol
or an owner that proves the operation never started, because a busy-looking diagnostic
after work began is insufficient.

Read [checked CQ waits](../reference/cq-wait.md),
[status observations](../reference/status-observation.md) and
[DMA ownership](resource-ownership.md#dma-unmap-completion-and-rejection).

## Connect readiness to its producer

Register interest in the exact resource that can unblock the operation, then
recheck its state before parking. Notify after producer guards leave. Retain and
cancel competing source/watchdog registrations through the same owning wait.

A reactor serving several sources must observe all of them. Bind accepted replies
and endpoints to its CQ, wait for the earliest remaining deadline and recheck
lifecycle after wakes. Waiting on an unrelated CQ cannot replace reply polling
unless the producer actually signals it.

When lifecycle publication already wakes that CQ, preserve a single delay
deadline and recheck lifecycle after notifications. Splitting a long delay into
short shutdown-polling sleeps creates idle work without improving that wake
contract. A hardware completion watchdog is needed only while the corresponding
work is outstanding, but receive-side hardware can still have work arrive from
outside the node while its transmit queue is empty.

Deferred notifications need a delivery boundary on every relevant control path.
Delivering only in an older thread's yield continuation misses fresh thread entry, and
parking before flushing the producer LP can strand its dependent worker. Incoming
stack delivery must preserve the architecture's IRQ and FP/SIMD handoff contract.
Readiness still grants no physical-release authority.

Read [scheduler waiter budgets](../reference/scheduler-waiter-budgets.md),
[thread retirement](../reference/thread-retirement.md) and
[scheduler state machines](../reference/scheduler-state-machines.md).

## Qualify the caller's cleanup context

Leaving a helper's own lock does not establish that cleanup is safe. Its caller
may still hold IPC, lifecycle, an allocator guard or an IRQ mask. Rust temporary
lifetimes and implicit field destruction can extend that context beyond the
visible scope. Bind a guard-producing result before matching when the scrutinee
would otherwise keep a guard alive through cleanup.

Review the complete call chain, including rejection, panic and abandoned
preparation. Prepare storage before serialization, detach into one owner, leave
the guards and explicitly finalize in the qualified context. Preserve an outer
IRQ mask, and never enable interrupts just to make a blocking helper work.

Changing an inner owner's destructor to retain backing does not qualify an active
containing destructor. That parent can still enter physical release or destroy
metadata. Test the relevant parent path with the actual enclosing guards held.

Keep large temporary owners in their containing operation across rejection when
possible, because scalar errors can leave ownership with the caller. Review compiled
frame sizes and the deepest cleanup tail on bounded kernel/boot stacks. A
complete by-value error can preserve ownership while still exhausting that stack.

When measured demand exceeds a fixed capacity, compare a modest increase with
structural redesign. Include the effective allocator/bootloader minimum,
per-instance and node-wide cost, scaling and headroom. Prefer the simpler design
when that memory cost is acceptable. Admission, ownership and cleanup guarantees
still need to hold independently of the chosen capacity.

Structural changes are appropriate when their purpose and tradeoffs are clear.
Give substantial restructuring a deliberate scope and validation boundary, and
do not introduce it prematurely as an incidental part of an unrelated fix.

Trace every scalar entry point when sharing a submission adapter. A copied
attachment can use unlocked preparation while its move or loan sibling still
allocates and rolls back beneath IPC. Keep root capture, complete temporary
ownership and post-guard disposal consistent across those modes, because sharing the
payload encoder alone does not establish that boundary.

Prepare failure-handling storage before pressure can prevent it. A coordinator
with a fixed production roster can keep its complete plan inline, avoiding
fresh allocation while publishing shutdown or transferring teardown owners.
That removes one admission dependency, but worker creation and each later cleanup
operation still require their own rejection and progress policy.

Admit the worker before committing the work it must execute. Making worker
creation fallible after ownership transfer still leaves accepted work without
execution capacity. A prepared local worker can stay non-runnable until the
transaction rechecks its inputs, then pin admission and input publication under
one retained local IRQ mask. Keep physical cancellation outside that handoff.

Capture failure diagnostics alongside the original operation before entering
the failing phase. A reporting helper that looks up the registry again can
deadlock beneath a caller's retained guard. Copied identity/phase fields can
explain a failure without granting cleanup or retry authority.

Read [locking](../reference/locking.md),
[cleanup gates G1/G4](../reference/cleanup-recovery.md#named-gaps-and-acceptance-gates)
and [publication boundaries](../reference/cleanup-recovery-details.md#c18-publication-rollback-and-detached-memory).

## Require the right physical completion proof

CPU TLB invalidation, thread quiescence, DMA drain, scratch release and a logical
socket-close reply establish different facts. Preserve each dependency until its
own proof permits release. A worker-return marker, missing registry entry or
timeout cannot substitute for that proof.

Record the destructive phase before hardware or physical release starts. Only a
complete retained owner with an explicitly retryable phase can continue. Once a
physical walk has partly returned frames, replaying its old addresses can free
reallocated memory. Failed reset or maintenance must preserve requester fences,
command-engine state and original charges.

Quarantine preserves safety while consuming capacity. Recovery requires eligible
complete ownership and separately authorized policy. Keep unsupported recovery
paths fenced rather than manufacturing completion by clearing counters.

Read [kernel frame retirement](../reference/kernel-frame-retirement.md),
[hardware quiescence](../reference/hardware-quiescence.md) and
[root recovery](../reference/root-recovery.md).

## Specify shared-memory accesses precisely

An owned mapping does not make a concurrent wire protocol correct. Define field
width, alignment, byte order, who may write each field and the ordering that
transfers a slot between producer and consumer.

The RNG failure demonstrated why a live 16-bit index must not be read or published
as two bytes: transition from `0x00ff` to `0x0100` can expose a torn `0x01ff`.
Checked aligned halfword access addresses that boundary, but payload visibility still
needs the separate descriptor/completion ordering contract.

For a CQ, the producer acquires `tail` before reuse and releases `head` after
initializing a record. The sole consumer acquires `head`, copies the record and
then releases `tail`. A fence after publishing `tail` is too late. Independent
readers need external serialization even when one library serializes its own
readers. Kernel bounds remain private, because writable user mirrors cannot authorize
kernel accesses.

Read [entropy](../reference/entropy.md) and the current
[CQ ring definitions](../../crates/knytos-syscall/src/lib.rs). The focused
[RNG](../reports/audits/2026-10-28-security-rng-ring-access.md) and
[CQ](../reports/audits/2026-10-29-cq-ring-ordering.md) reports retain the examples.

## Reject incomplete protocols and persistent state

External protocols can define extensible offer lists. Ignore an unknown offer
only where that field's specification permits it, but still validate complete
lengths, storage bounds and the actual selection. A parsed algorithm offer is
not permission to activate a provider or sign with an unoffered/forbidden scheme.

Use one complete bounded internal grammar. Validate counts, lengths, full
identities, attachments and tags before mutation. A clamped prefix or missing
field default can change identity or authority while appearing successful.
Update parser, encoder, SDK, fixtures and living documentation together.
Preserve each operation's rejection categories when sharing validation: identity
grammar, signature rejection, capacity and timeout carry different meanings for
callers.

Distinguish an absent store from unreadable, corrupt, unsupported or incomplete
metadata. For example, only two successfully read zero-filled object-store
superblock slots authorize first-boot formatting. Restore rejection must leave
live application state unchanged and stop Raft publication. Format changes to
deployed stores require an explicit interruption-tested migration preserving
committed and election state.

Read [protocol simplification](../reference/api-simplification.md),
[object-store format](../reference/object-store-format.md),
[catalog snapshots](../reference/catalog-snapshots.md) and
[Raft persistence](../reference/raft-persistence.md).

## Keep security guarantees and qualification scope explicit

Signatures approve artifacts and mutations. Production trust also needs protected
boot, installed-state rollback resistance and key custody. Peer authentication
needs enrolled identities and role/session/freshness binding. Credential expiry
depends on authenticated security time, and a nonzero SNTP sample cannot supply it.
Local zeroizing owners cover named storage when their destructors execute, but
forced termination and compiler or physical copies need separate treatment.
An opaque destructor can forward to a payload that retains secret state. Review
the concrete owner and workspace feature selection, including test dependencies.
Returned bytes still need their caller's lifetime policy.

Similarly, a bounded pool proves admission limits, while essential-service
progress requires concurrent workload qualification. Combine hostile ordinary
allocation and client traffic with healthy management, timer and teardown work.
Choose deadlines before the run and check charges after both confirmed and
uncertain cleanup. Fixed platform headroom alone does not prove fairness.

Keep tests discriminating: exercise the real production boundary and an unsafe
control where useful. Separate fixture assumptions from production guarantees, because
one LP's IRQ mask does not isolate a sponsor shared with other LPs. A passing
repeat does not explain a failed run. Finite models check their stated
abstractions, and QEMU process loss does not qualify device power-loss durability or
physical hardware recovery.

Record both endpoint implementations when reproducing a protocol failure.
The same client binary can encounter a different external tool through a changed
working directory/PATH. Capture the failing phase, exact I/O boundaries and peer
handshake before cleanup removes them, because a numeric error and an isolated passing
repeat cannot establish a scheduling cause. Preserve original failed captures
separately from later controlled reproductions.

Budget fixture composition explicitly. A rollover workload with its own deadline
and several deliberate timeout controls can each behave correctly while their
sum exceeds an unrelated outer verifier budget. Run independent properties in
separately bounded owning probes, retain the concurrent pressure, and require all
results and teardown before passing. Record that change in qualification scope:
separating fixtures neither improves production latency nor proves fairness.
Do not restart an accepted operation's deadline when reporting phase progress.

Boot a configuration that never admits regression fixtures. A successful
integration suite can conceal operational initialization performed by its own
verifier. Keep first-boot service installation and readiness in the operational
launcher, while tests observe that boundary without being required to create it.

Keep verifier admission consistent with the selected fixture's registered set.
An isolated shutdown must not start an unrelated verifier whose later success
is unregistered. Early poweroff on one architecture can hide that background
failure while another architecture exposes it after the shutdown verdict.

Read [production milestones](../reference/security-remediation.md#production-security-milestones),
[secret-state limits](../reference/secret-state-lifetimes.md),
[resource qualification](../reference/security-remediation.md#sec-07-bounded-resource-admission)
and [testing](testing.md).

## Firmware handoff and cleanup

Capture boot inputs once and give a child a device backed by those exact bytes.
Hashing disk files before handing the child mutable paths leaves a gap. A
snapshot preserves input identity but cannot authenticate the verifier revision,
fence privileged TPM writers or release a recipient key. Keep those gates
separate from loader compatibility and kernel entry.

Authorize executable identity independently of its signing certificate when
older images signed by the same key must be excluded. Validate the complete
replacement firmware database before publishing it, including absence of broad
certificate authority. Use the established PE/COFF digest implementation;
Authenticode identity is distinct from a whole-file digest. Also test direct
entry into every admitted child: a firmware allowlist enforces membership,
not parent/child order, installation atomicity or recipient custody.

A TPM policy assertion and a writer fence have different lifetimes. `PolicyNV`
checks its operand when evaluated; hold verified exclusion through key release.
Compare the complete installed identity using bounded operands, and require
policy-only object attributes so empty-password authorization cannot substitute
for the intended policy. Qualify changes after policy evaluation as well as
before it. Host-injected PCR values demonstrate enforcement, not firmware origin.

Acquire every participating NV lock before exposing a fence. Keep the complete
transport and attempted phase on an uncertain response; checking only successful
lock counts loses a potentially accepted command. Verify exact locked public
names afterward, and borrow the resulting owner into selection. Block that owner
on later observation errors rather than construct a replacement store. Treat
native PCR snapshots as observations: expected release values require independent
protected provisioning at the intended measurement phase.

Revalidate installed state in the consuming kernel through its captured hardware
transport, including the exact locked public profile and a stable full snapshot.
Delivered module bytes are a comparison input, not a protected-store replacement.
Carry the TPM engine/fence with the prepared trust and through publication; never
replay firmware lock acquisition or release the mapping on uncertain completion.
Select FIFO/CRB and firmware invocation from validated discovery, with independent
Arm/x86 qualification. Missing early IRQ readiness needs a bounded terminal poll
policy that preserves the caller's mask and complete accepted owner.

Keep measured boot distinct from verification and custody. Limine PCR 8/9
measurements need approved expectations at the actual kernel-side release phase.
Production should keep ciphertext on persistent storage and protect node-local
key use/release with enrolled TPM identity, complete installed state, rollback
policy and privileged-writer/reset exclusion. A sealed key released into RAM
still requires owned lifetime and erasure; enabling measurement is not permission
to enable the production build mode.

Separate firmware coverage from a working device path. Static SDT readers do not
implement an AML namespace, and a narrow FDT resource parser is not an operational
device-tree backend. Track required/malformed/absent resources and implicit
platform defaults independently; see [platform discovery](../reference/platform-discovery.md).
Capture all ACPI table bytes once into bounded kernel-owned storage before
consumers run. Validate source backing before reading a header or body; a valid
checksum cannot make an arbitrary physical pointer safe. Later namespace
execution needs explicit budgets and operation-region ownership, including its
pre-key bootstrap dependency; see the [namespace contract](../reference/acpi-namespace.md).
An interpreter's loop timeout does not supply a cumulative evaluation budget.
Check table loading, nested errors and dynamic-load opcodes as well as requested
methods. A compatibility-oriented engine may retain a namespace prefix after a
load error; admission must reject that complete evaluation. Qualify actual
allocation disposal, including disabled predefined objects outside its tree walk.
Copy complete bounded package results before releasing the interpreter borrow;
share payload/node/depth limits across the whole result and publish no prefix.
Keep missing descriptions distinct from policy-denied I/O. Capture real firmware
through the existing validated catalog rather than a second physical scanner;
bind complete export bytes to actual successful boot artifacts.
Decode resource templates transactionally: check the whole descriptor stream,
terminal tag, checksum policy, span arithmetic and supported semantics before
returning a description. Reject unsupported alternatives or resource-source tails
rather than keeping an earlier usable prefix. Preserve address translation,
producer/consumer role, ISA-versus-GSI identity and electrical flags. Firmware
memory hints cannot select CPU mapping attributes. Description validation still
needs namespace/topology reconciliation before device authority; see the
[current-resource profile](../reference/acpi-resources.md).
Decode routing packages with exact field types and width checks before narrowing.
An integer source is direct only when it is zero; a link needs an engine-tagged
name path with its originating scope. Preserve the descriptor ordinal rather
than selecting the Nth interrupt, and keep ISA/GSI and electrical distinctions.
Reject duplicate device/pin entries even when identical. Copied path text cannot
establish namespace identity or authorize route publication; see
[PCI route descriptions](../reference/acpi-routing.md).
Retain the actual engine namespace through link resolution and copying; manually
joining a scope string to a leaf cannot reproduce AML lookup and shadowing.
For a static observation profile, inspect constant members without invoking
methods between identity, status and resource reads. A method-valued attribute
must reject before execution. Record absent-status defaults explicitly, check
every device ancestor, and reject aliases/unsupported identities. Host snapshot
indices do not supply native generation ownership or resource admission.
Capture a complete interrupt profile before secondary startup: a valid early
entry does not authorize access when later entries are malformed. Preserve
resource spans and explicit optionality; an address resembling a known board is
not evidence of an MSI device. Resolve redistributors by advertised CPU identity
and bounded hardware affinity reads rather than dense-core arithmetic.
Bind timer enablement and IRQ dispatch to the same captured firmware description.
An informational dispatch-number setter must not pretend to rewire a fixed PPI.
Validate the counter rate before duration arithmetic and each LP's publication;
that does not authenticate time or prove counter progress. Optional console
failure disables the sink rather than selecting a guessed UART/IRQ or replaying
initialization after uncertainty.
Capture the firmware conduit before shutdown rather than reparsing firmware
after services have drained. A full AML interpreter still needs static table
validation and captured resources. For indexed interrupt controllers, validate
both the advertised window and actual pin count before public vector claims.
Test a nonzero destination through mask/unmask: a half-word mask can erase
ownership-relevant routing even when a controller at the expected address boots.
FIFO's CommandReady can abort accepted work, so it cannot discover quiescence.
Require the existing complete reset/handover owner before initial access; permit
response acknowledgement only after exact confirmed drain. Retain the attempted
phase on failure and never turn a short response into responseRetry/replay.

Bind separately signed release enrollment to complete installed state, approved
PCR values and the sealed object's exact public Name/policy. A valid enrollment
signature cannot rewrite a TPM object's policy. Retain one session phase through
creation, policy evaluation, Unseal and confirmed flush; expose no key before
that flush completes. On uncertainty, erase local secret bytes, retain the whole
session/fence owner and prohibit transport reentry. A functional native policy
session does not establish physical channel authentication or encryption.

Use the lifecycle for the actual firmware image class. Application exit unloads
an image; resident driver return has different obligations. Observe the owned
image after rejected startup before attempting unload. A failed unload cannot
authorize release of its boot device.

A producer's successful teardown status may omit a dependent operation's
failure. Disconnect filesystem drivers before RAM-disk unregister and check
actual device absence before freeing backing. Preserve the path before firmware
destroys its original. Keep uncertain complete owners terminal and non-replayable.
See [the boot contract](../reference/boot-installation.md#return-and-teardown).

A complete installation can change its executable or management resource while
retaining the same signed policy. Carry its complete digest through early
selection and final publication. Comparing only policy identity loses that
binding. Authenticate management before selecting the artifact key, retain the
already-open owner, and transfer it outside policy guards. Rejection must return
the complete owner; implicit secret field destruction under a policy lock is
not a rollback path.
