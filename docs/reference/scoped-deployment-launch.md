# Scoped deployment launch and retirement

`knytos_rt::owned::launch_scoped_artifact(artifact, artifact_len, descriptor,
descriptor_len)` is the sole scoped application-launch API. It consumes two
`OwnedMemory` values and returns `Result<DeployedArtifact, ArtifactLaunchError>`.
The signed descriptor's complete name is authoritative; there is no packed-name
argument, named alias, independently supplied retirement name or public
ASID-only scoped owner wrapper.

## Register boundary

Syscall `SpawnArtifactScoped` (76) takes four arguments:

| Register slot | Meaning |
| --- | --- |
| 1 | ELF memory capability |
| 2 | Exact ELF byte length |
| 3 | Signed descriptor memory capability |
| 4 | Exact descriptor byte length |

On ARM these are `x1`–`x4`; on x86 they are `rdi`, `rsi`, `rdx`, `r10`.
Success returns ASID in `x0`/`rax` and the verified artifact principal in
`x1`/`rdi`. Rejection returns `(0, 0)`. The kernel derives the principal from
the descriptor name and publishes that same principal in its deployment record
only after signed ELF/descriptor verification and successful scoped launch.

Both memory capabilities are consumed on every submitted outcome. Duplicate
input handles reject and are closed once. Local runtime length rejection
precedes submission and releases both Rust owners normally. The runtime maps
neither buffer and adopts no new scalar memory owner; successful submission
constructs `DeployedArtifact` directly from the returned launch receipt.

The ARM wrapper uses the four-argument, two-result emitter with memory effects;
it does not declare `nomem`. The old five-argument scalar-result emitter has no
remaining callers and is removed on ARM, x86 and unsupported-target stubs.
The old packed-name scoped API and its named wrappers are removed together.
Scoped launch now accepts signed `CDEPLOY6` variant descriptors; all services must be rebuilt
for this register contract. No earlier arity is decoded or translated.

## Application configuration

The signed descriptor's optional [environment](application-environment.md)
record is copied into the existing read-only launch manifest. Prepare its full
entry and byte capacity before creating the domain. This adds application data,
without changing grant authority, scoped receipts or the four-register launch
contract. Encrypted operational-profile launches publish the same signed field
alongside their independently owned profile.

## Deployment record admission

Scoped application launch and encrypted connector pickup share one fixed
node registry sized by trusted `resource_policy.local.deployed_domains`
(64 slots by default, validated in `1..=1024`). A slot is reserved for the descriptor-derived nonzero
principal before the launch callback runs. Preparing and published entries both
consume capacity and fence duplicate principals. Concurrent callers cannot
pass independent length/name checks and then overbook the registry.
The [deployment campaign profile](../../crates/catten/src/resource_policy/deployment_campaign.rs)
selects 128 slots for cohorts retaining more than 64 desired deployments. Every
other default and the one-shot reservation/publication/retirement contract stays
the same. A C entry point exiting or aborting does not retire its scoped owner;
capacity remains occupied until explicit confirmed deployment retirement.

The consuming preparation retains its exact slot, principal and nonreused serial
while cryptography and domain construction run outside the registry guard.
Successful signed launch publishes its complete `DeployedDomain` into that same
slot without allocation. Removing another record does not move slots or invalidate
an outstanding preparation. Completed retirement detaches its record before
post-guard disposal. Connector plaintext scratch reserves fallibly, under its
existing zeroizing owner, before HPKE writes; allocation rejection starts no domain.

| Phase/outcome | Registry treatment |
| --- | --- |
| Full registry, zero/duplicate principal or exhausted serial | Reject before entering the launch callback. |
| Ordinary launch rejection returning no running domain | Consume the exact preparation and release its bookkeeping slot. This does not refund root/backing charges or prove physical rollback. |
| Launch success | Consume the preparation and publish once; no second admission or fallible record allocation. |
| Abandoned preparation | Keep its principal/capacity fenced. There is no automatic cancellation, takeover or recovery owner. |
| Retirement observes a preparing principal | Return Pending, without runtime-page access, forced cleanup or an absent/completed result. |

Fixed bookkeeping uses inline kernel storage; it does not establish general heap/principal
admission or sustained fairness. Host controls hold all concurrent preflights
before publication, check slot/serial reuse and trace allocation-free cycles.
A serialized kernel fixture exercises the production preparation, rejected and
successful callbacks, unlocked construction and Pending retirement against an
exact unstarted root. Native concurrent EL0 launch flooding and real profile-OOM
injection remain separate qualification.
The [mixed-ISA deployment control](../reports/audits/evidence/2026-10-30-controller-query-validation.json)
also drives the real agent through scoped launch, pinned generations 1–3,
kernel-returned principals, cooperative migration and zero-grace forced
retirement on ARM/Intel. It qualifies serial launch and slot reuse, without
exercising simultaneous launch pressure or full registry occupancy.
The [qualification record](../reports/audits/evidence/2026-10-30-deployment-record-admission.json)
retains the pre-boot signing interruption separately from the passing native
security/management and isolated shutdown controls.

## Local deployment image cache

When no S3 connector is registered, the agent first reads the immutable selected
version from `artifact_object_id("sha256-" + lowercase_hex(signed_elf_sha256))`.
It can then try the logical-name entry used by staged boot images. These are
ordinary reserved artifact objects in the current store format; both paths
require the complete descriptor digest and the ELF signature bound to the
complete descriptor name before launch. The truncated object ID is a locator,
not authentication. Multiple signed versions of one name can coexist in a
preseeded image without overwriting the named boot entry. A missing, malformed,
wrong-digest or wrongly signed cache entry supplies no executable image.

## Retirement owner

Keep `DeployedArtifact` until explicit `poll_retire` returns `Ok(true)`. Pending
or rejected retirement retains that owner; its existing best-effort Drop
fallback requests forced retirement of its returned principal. Node shutdown
keeps its existing enclosing-deadline and reason contract. Neither success
receipt nor a scalar error authorizes replay of uncertain physical cleanup.

After successful reclamation and registry removal, outside the registry guard,
the supervisor logs `retirement completed` with the captured address-space
identifier, root generation, nonzero principal, reason and separate
`acknowledged`/`forced` dispositions. Pending and rejected retirement emit no
completion. The existing `shutdown acknowledged` record remains conditional on
cooperative acknowledgement without forced retirement. Exited/aborted C fixtures
can complete deployment retirement without such an acknowledgement. These
records observe the existing owner; they neither grant retirement authority nor
substitute for its confirmed completion. A per-domain node-shutdown
acknowledgement precedes the deployment agent's application-drained transition. The node coordinator still
requires its own service and device reclamation receipts before poweroff.

Retirement syscall 65 and its shared kernel state machine require a nonzero
principal. Zero returns `u64::MAX` before acquiring or changing the deployment
registry. The unused `retire_artifact()` wrapper and singleton-selection branch
are removed. An absent nonzero principal still reports completed/absent, as
required by an owner's repeated completion observation.

This reuses the current deployment/closing-root owners and C18 policy. It adds
no registry, recovery ticket or physical-completion proof. Principal identity
does not replace exact root generation, retirement claims, admission charges
or hardware quiescence.

## Remaining removal

S04b2a removes descriptor-less syscall 64 and its runtime/SDK wrappers,
plus the packed catalog deploy/query operations. All active application rollout
fixtures use signed descriptors and scoped launch; retired opcodes reject.
S04b2b also removes redundant primary/object/digest record fields across
controllers, replication and persistence; signed replica variant pins remain. The encrypted connector pickup has
a distinct authenticated target and remains a separate API.

See [administration contract](deployment-administration.md) and its
[removal evidence](../reports/audits/2026-10-13-protocol-simplification-administration.md).

See [batch evidence](../reports/audits/2026-10-13-protocol-simplification-launch.md).
