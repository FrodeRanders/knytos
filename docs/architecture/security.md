# Security architecture

**Use Knytos on an isolated development network with disposable credentials
and data. Keep production trust disabled.** The strongest boundary is local.
The kernel can bind a signed executable to an exact running domain and
enforce the rights it receives. Establishing which installation, peer and
time source to trust across restart remains the main production constraint.

Three questions determine whether a security claim holds.

1. Who may make this decision, and what evidence does the receiver check?
2. Which authority survives delegation, replacement or a restart?
3. Who owns accepted work until it is safe to release the resources?

This page traces those questions through the current AArch64 and x86-64
design. The [security ledger](../reference/security-remediation.md) defines
release gates. The [review priorities](#review-priorities) below are proposals.

## Threat model and trusted components

Assume a deployed application can issue arbitrary syscalls, fail mid-call
or consume its admission budget. Treat incoming packets, requests, stored
bytes and runtime status as untrusted inputs. Assume that clocks, services,
devices and storage can stop making progress. A signature authorizes a
specific statement. It supplies no guarantee that the signed code behaves
correctly.

The trusted computing base depends on the property being protected.

The artifact signer also trusts its build environment. Protect source and
dependency selection, toolchains and release signing before accepting an
image. The [dependency gate](../reference/dependency-advisories.md) checks
the Rust lockfile. C sources, firmware and guest runtime inputs need their own
provenance and review. A signed ELF preserves an approval made at that boundary.

| Property | Components that must behave correctly | Limit of containment |
| --- | --- | --- |
| Domain and memory isolation | CPU and platform, boot chain, kernel loader, syscall entry, scheduler, capability tables, page tables and IOMMU | A kernel compromise invalidates the local guarantee. The [EL2 design](el2-capability-root.md) is exploratory. |
| Local service access | Kernel plus the issuing service, local name service (`ns`), grant controller and service implementing the operation | IPC authenticates the immediate caller. A broker must validate any authority it exercises for someone else. |
| Cluster decisions | Signing authorities, controller, DNS catalog and Raft voters, deployment agent, storage and isolated network | Assume cooperating voters and a trusted fabric. Consensus orders proposals. It cannot establish who sent a frame or tolerate arbitrary malicious voter behavior. |
| Credential confidentiality | Provisioning host, kernel and each domain that receives plaintext, plus its entropy source | A connector can read its own profile. Both management services receive the server key. A read-only mapping still permits disclosure by the recipient. |
| Availability and reclamation | Scheduler, admission and teardown paths, service reactors, interrupt and device completion | Retaining uncertain work protects against early reuse. A retained resource can remain unavailable indefinitely. |

The intended isolation unit for a native C program or BEAM instance is its
Knytos domain. Its threads, runtime and in-process code share that domain's
authority. Use separate deployments for workloads needing separate kernel
boundaries. A language-level process exit cannot certify
[domain retirement](../reference/erts-lifecycle.md). Physical tamper resistance,
side channels and independent verification of firmware or guest runtimes
are outside this assessment.

## From boot to a running service

```mermaid
flowchart TD
    B["Development boot or x86 test fixture"] --> T["One kernel policy and recipient key"]
    T -->|artifact key| L["Platform image verification"]
    T -->|public policy| C["Controller and DNS catalog"]
    T -->|public policy| A["Node agent"]
    T -->|open sealed resource| H["httpd and deployd"]
    O["Enrolled operator"] -->|mutual TLS| H
    H -->|deployd forwards signed requests| C
    C -->|assignment and variant| A
    S["Bootstrap S3 connector"] -->|artifact and sealed profile| A
    A -->|agent-only syscalls| K["Kernel launch checks"]
    T --> K
    K -->|descriptor and CALL to grantctl| D["Application domain"]
    K -->|read-only secret profile| P["Connector domain"]
    D -->|request named rights| G["grantctl and local ns"]
    G -->|client connection| D
    D -->|granted operations| P
```

The diagram follows authority and data flow. The [boot selector](../../crates/catten/src/service/admission.rs)
chooses an artifact key before platform loading. The [launcher](../../crates/catten/src/service/launch.rs)
opens any sealed management resource against that selection, then publishes
the policy once for the operational consumers. The [build gate](../../crates/catten/build.rs)
rejects production. Both available boot modes depend on public fixture trust.
A release build and a successful policy verification are insufficient
evidence of protected installation.

| Authority | Decision | Scope |
| --- | --- | --- |
| Bootstrap signer and protected platform state | Which cluster, policy revision, digest and role keys may boot | [Exact boot verification](../reference/bootstrap-trust-policy.md#exact-boot-selection) exists. The transaction core and host NV commits exist. A public native UEFI guard checks installed state. Production enrollment, complete boot enforcement and key release remain open. |
| Artifact signer | Which ELF, logical name and class the loader accepts | The class influences administrative roles. The name determines the stable principal across upgrades. |
| Deployment signer | Which executable variants, placement, limits, environment and grants are allowed | Development uses the same signing key as artifact approval. The production design needs independent authorities. |
| Operations signer | Which connector bindings, ingress assignments and sealed management profiles are approved | These duties share one role key. An enrolled TLS administrator needs a separately signed body to submit a change. |
| Recipient key | Which operational and management resources the kernel can open | Both use the installed recipient with distinct contexts. Compartmentalization of plaintext depends on the receiving domains. |

**Installation must select a complete configuration.** A sealed management
resource binds the policy but the policy alone cannot distinguish multiple
valid resources signed for the same revision. For production, bind the exact
executable set, policy revision and digest, management resource digest and
recipient identity in one protected installation decision. Serialize updates,
recover interrupted commits and refuse unknown state. A rollback of a whole
previously valid set must be rejected even when each signature verifies.
Specify a separately authorized recovery path before enabling production.
The [installation transaction core](../reference/boot-installation.md) implements
complete selection and commit ordering against a required protected-store
interface. The slot/counter backend runs against a software TPM in host
qualification. A public UEFI guard also reads native TCG2 state, checks the
captured selection and loads its exact EFI buffer under Secure Boot.
The public captured-state kernel fixture independently verifies locked TPM state
over native CRB and compares its complete snapshot with the delivered record.
It verifies every delivered input,
authenticates/decrypts management before artifact authority selection, and retains
the complete installation digest through policy publication. Its prepared secret
owner moves into composition without another source lookup, while the published
trust retains the TPM engine/fence. This still assumes authenticated platform
discovery and chain origin and uses public fixture enrollment/recipient material.
A separate disposable
firmware policy authorizes only selected guard/child Authenticode identities
and rejects a retired guard despite its trusted-certificate signature.
An enrolled child can still execute directly: image membership does not establish
parent/child order or protected recipient release. Production firmware-variable
rollback protection, enrollment, TPM identity/writer exclusion and
recipient custody remain open. See
[management enrollment](../reference/management-tls.md#complete-boot-resource-and-enrollment).

A host software-TPM fixture now seals a fresh recipient under PCR, complete
installation-state and Unseal-only policy, with verified boot-time NV write locks.
The released key opens the installed management resource. Synthetic measurements
and startup-scoped locks do not authenticate native entry or establish protected
cross-reboot custody. Production custody and hierarchy/recovery integration remain open.

The explicit native fenced fixture now acquires and verifies that startup-scoped
NV profile before selection. It retains the full transport and attempted phase
through rejection/child use and blocks observation replay. Firmware PCR 4/7
capture precedes child loading; the signed image-change control isolates a PCR 4
change from unchanged PCR 7. These observations are not protected enrollment or
a recipient-release authority. A separate [native recipient fixture](../reference/boot-recipient-release.md)
now verifies signed enrollment for complete state, expected PCRs and an exact
policy-only TPM object. It releases a fresh key, authenticates installed management
and retires its local secret owners before child entry. Protected kernel consumption
and physical TPM/channel custody remain open.

Production node custody should leave only ciphertext and public enrollment on
the NVMe object store. Each enrolled TPM protects a sealed recipient secret or
an appropriate non-exportable asymmetric key, with release/use authorized by
approved boot measurements and complete rollback-resistant installed state.
Limine's measured configuration records configuration/kernel in PCRs 8/9;
measurement alone is not verification against an approved reference. A sealed
key becomes plaintext in RAM after release and needs the same owned lifetime
and erasure as other secrets. The current release fixture's PCR 4/7 policy does
not yet qualify that kernel-side phase. FIFO and CRB transports, including Arm
firmware discovery/start methods, are separate platform acceptance gates. See
[transport profiles](../reference/boot-installation.md#native-tpm-transport-profiles).

## Local authority and revocation

Hardware discovery is part of the privileged admission boundary. Working ACPI
table readers coexist with unfinished general AML namespace and device-tree
backends. A narrow TPM parser supplies no general bus/interrupt/power discovery.
Current GIC/MSI profile assumptions and missing/malformed resource distinctions
need independent qualification before production. See
[platform discovery boundaries](../reference/platform-discovery.md) for current
coverage and the work order; static table support does not require implementing
every AML method, but it does require rejecting invalid required resources.

The [loader](../../crates/catten/src/service/loader.rs) derives a stable
[principal](../../crates/knytos-launch/src/lib.rs) from the signed logical
name. That continuity matters for [stored object ownership](../reference/object-store-format.md)
and [backing charges](../reference/principal-backing-admission.md). Approving
new code under an existing name is a decision about inheriting that identity.
Keep the signed name under the same ownership review as the key.

Three further identifiers answer different questions.

- The [IPC envelope](../reference/ipc-receive.md) identifies the immediate
  sender by address-space ID **and generation**, principal and roles.
- The [descriptor digest](../../crates/catten/src/memory/mod.rs) identifies
  the policy admitted for that running instance.
- The local publication generation identifies a service binding. The
  deployment generation identifies a catalog assignment for readiness.
  Neither one confers the right to retire a domain. The agent retains the
  [kernel launch receipt](../reference/scoped-deployment-launch.md).

An application requesting a Kafka connection illustrates the distinction.
The [supervisor](../../crates/catten/src/service/supervisor.rs) gives it a
read-only descriptor and a call connection to `grantctl`. The
[controller](../../crates/knytos-services/src/bin/grantctl.rs) checks the
sender, kernel-attested descriptor digest, service name and requested rights.
[`ns`](../../crates/knytos-services/src/bin/ns.rs) checks the administrator
role and service ceiling, then delegates a mintable connection to the
controller. The application receives only the approved client rights.
[Kafka](../reference/kafka-client.md) enforces endpoint operations and topic
scope. A `CALL` grant alone cannot describe which records may be produced.

**The controller is a trusted policy decision point.** Direct authorized
lookup consults a mutable subject rule. The controller path uses the signed
descriptor in its place. The [policy engine](../../crates/knytos-authorization/src/lib.rs)
marks the latter with policy version zero. The kernel restricts descriptor
attestation to the designated controller, while the name service checks a
role for its privileged lookup. The [bundle policy](../../crates/knytos-services/artifact-policy.tsv)
classifies `grantctl`, `clusterctl` and `servicemgr` as administration
artifacts. The loader assigns both policy administration and service management
to that class. Split those duties and give controller mediation its own
launch-bound authority. Keep platform resource classification independent.

| Change or observation | What it establishes | What can still be live |
| --- | --- | --- |
| Edit a local subject rule | Direct decisions must use the current rule | Descriptor grants and delivered connections |
| Commit a replacement deployment | New desired generation and replica selections | Old instance, endpoint, accepted work and original charges during reconciliation |
| Close or replace a publication | Future resolution follows the current binding | Existing connections until their endpoint closes, plus previously accepted operations |
| Remove an enrolled TLS leaf in a replacement configuration | New handshakes against that configuration reject the leaf | Old factories, live sessions and accepted controller calls need their own retirement |
| Expire an ingress assignment's admission window | The leader checks the window on new admission | Committed desired state until a signed replacement or withdrawal |

For a selective, immediate cutoff, use an explicitly revocable session at
the resource server and define the fate of already accepted work. For a
whole-service cutoff, close the old endpoint and confirm retirement.
[Authorization semantics](authorisation-policy.md) describe prospective
revocation. A timeout alone authorizes neither resubmission nor early release.

## Cluster traffic

The [management listener](../reference/management-tls.md) authenticates an
enrolled certificate, checks the chain and assigns reader or administrator
permissions. The [deployment input handler](../../crates/knytos-services/src/deployment_input.rs)
checks permission before controller dispatch. The P-384 mutual TLS session
ends at the receiving service. The [controller relay](../../crates/knytos-services/src/clusterctl_relay.rs)
checks deployment and release signatures and passes other bounded envelopes
to the [DNS leader](../../crates/knytos-services/src/bin/dns.rs) for their
specific checks. A committed release can still be waiting for retrieval,
launch and exact-generation readiness.

**Protecting just one cluster protocol would leave the trust boundary
incomplete.** The current internal paths assume an isolated network.

| Path | Current decision | Production requirement |
| --- | --- | --- |
| [Discovery](../reference/discovery-protocol.md) and [node naming](../../crates/knytos-services/src/node_identity.rs) | Cluster and frame checks yield routing hints. A persisted name is a locator. | Provision an independently verifiable node identity. Treat discovery as an address hint even after enrollment. |
| [Direct Ethernet Raft RPCs](../../crates/knytos-services/src/relmsg_transport.rs) | Votes, log replication and snapshot transfer use the dedicated transport. | Authenticate both endpoints and the cluster, protect contents and restrict each action to the appropriate membership state. |
| [Reliable messages](../../crates/knytos-protocol-msg/src/lib.rs) | Join, catalog relays and remote calls use sequencing and correlation. | Separate admission candidates from members. Bind the authenticated origin, role, direction, session and freshness to the specific operation. |
| [Frame router](distributed-l2-ingress.md) | Committed membership, route checks and readiness epochs select eligible backends. | Protect the forwarding path independently and retire authorization when membership changes. |

Use an established authenticated transport or protected network layer
covering these paths. Keep the application checks on signed objects and
membership. A secure channel to a member alone cannot grant that member
permission to perform every operation. Include peer removal, node restart,
concurrent membership changes and credential rotation in the acceptance tests.

**Outbound traffic has independent policy.** [S3](../reference/s3-client.md)
and [Kafka](../reference/kafka-client.md) profiles select transport and
credential scope. Require verified TLS for production profiles. The optional
[OTLP exporter](../reference/otlp-export.md) currently sends metrics in clear
over HTTP. Keep it disabled outside a protected collection network.

The [entropy contract](../reference/entropy.md) is another platform dependency.
Security-sensitive callers reject unavailable entropy. Provisioning must also
qualify the selected hardware or virtual source. Changing a TLS curve does
not establish the quality of that source.

## Time, storage and recovery

**The clock is a shared trust dependency.** The [time service](../reference/time-service.md)
checks SNTP sample consistency. Holdover advances a stored calibration without
knowing powered-off duration. The [scalar time reply](../../crates/knytos-services/src/bin/time.rs)
omits synchronization state and uncertainty. Consumers differ in what they
can establish.

| Consumer | Evidence available at the decision |
| --- | --- |
| [Management](../../crates/knytos-services/src/management_io.rs) | Positive scalar at connection setup, advanced with monotonic ticks. [Session checks](../../crates/knytos-management-tls/src/session.rs) reject observed rollback, loss or expiry. |
| DNS operations, ingress and shutdown admission | The leader evaluates signed validity limits against a scalar UTC sample. |
| [Agent](../../crates/knytos-services/src/bin/agent.rs) and [kernel pickup](../../crates/catten/src/syscall/mod.rs) | The authorized agent includes UTC in the package. The kernel checks expiry using that supplied value. |
| [S3](../../crates/knytos-services/src/bin/s3.rs) and [Kafka TLS](../../crates/knytos-services/src/bin/kafka.rs) | A synchronized snapshot with positive UTC. Synchronization alone gives no cryptographic provenance. |

An established management session projects its anchor locally. That
projection alone cannot report later loss or compromise of the upstream
time source.

Provide one authenticated time service with an explicit bootstrap trust
anchor, a freshness bound, an uncertainty interval and a restart rule.
The bootstrap path must work before ordinary certificate validity can be
trusted. For a bounded validity window, require the entire estimated time
interval to fit inside the window. Have the final enforcement point verify
the sample's origin and age. Keep scheduler, RPC and drain deadlines on the
monotonic clock.

**Durability and freshness have different owners.** The
[object store](../reference/object-store-format.md) uses owner checks and
corruption detection. [Raft persistence](../reference/raft-persistence.md)
requires a complete state/log pair and [catalog restore](../reference/catalog-snapshots.md)
validates a candidate before publishing it. These checks do not prove
that a valid pair is the newest one. Define which security decisions must
survive restoration of a disk image. Protect the corresponding revision floors
or require reconciliation with an authenticated authority before resuming
issuance. Never treat unreadable state as fresh enrollment.

**Resource retention is a security decision.** The kernel reserves
[capability storage](../reference/capability-admission.md) before publication.
[IPC delivery](../../crates/catten/src/ipc/message.rs) keeps queued attachments
hidden until receipt. After cancellation or shutdown, the complete operation
must retain its roots, pins and charges through confirmed release.
[Thread exit](../reference/thread-retirement.md), CPU invalidation, DMA
completion and device reset each require their own evidence. An uncertain
device can remain fenced even after its driver exits. Preserve that fence
and reserve headroom for cleanup. The remaining question is whether
management and retirement can make progress together under pressure on
all supported backends. See [cleanup ownership](../reference/cleanup-recovery.md)
and [hardware quiescence](../reference/hardware-quiescence.md).

CPU authority is a separate availability boundary. The kernel's per-LP
round-robin quantum and thread limits do not provide a delegable CPU budget
for service work. Retained allocation sponsorship does not charge a server's
execution to the client that caused it, and authenticated immediate-caller
identity does not establish transitive client attribution. A deadline limits
observation; it neither terminates accepted work nor bounds its CPU use.
The [Composite comparison](../research/related-systems.md#27-composite-resource-management-attribution-and-temporal-authority)
identifies temporal capabilities as relevant prior art for this open design
question. Essential-service progress still requires concurrent-load
qualification under the existing resource gate.

## Review priorities

| Order | Decision to implement | Evidence required before relying on it |
| --- | --- | --- |
| 1. Protected installation and recovery | Bind the complete boot selection to rollback-resistant state and provision separate role keys. Limit key release to that selection. | On both architectures cover interrupted and concurrent updates, stale images and resources, custody failure and P-384 credential replacement across reboot. Qualify each physical platform separately. |
| 2. Peer identity and security time | Use the installed anchors to bootstrap both services independently. Make identity and time requirements explicit at each consumer. | Every cluster path rejects unapproved or retired identities. Every expiry consumer rejects missing, stale or overly uncertain evidence, including after restart. |
| 3. Least privilege and accountability | Separate controller mediation, policy mutation and service management. Define when revocation takes effect for each resource. | Verify each role in isolation. Follow a grant from authenticated request through delegation and final delivery, including denial, cancellation and service replacement. |
| Parallel work on availability | Complete the [resource and recovery plan](../reference/security-closure-plan.md#combined-acceptance-matrix). | Show essential-service progress alongside pressure, active I/O and teardown. Check original charges after confirmed and uncertain cleanup. |

For accountability, correlate the operator certificate digest, signed request
digest, committed generation, selected node, launch principal and exact
domain generation. Record the service generation and final delivery outcome
for a grant. A local `ns` audit entry describes its own delegation, and an
ingress decision describes permission to submit. Neither proves successful
execution. Bound the records, exclude secrets and define how to handle an
unavailable audit sink.

## Assurance scope

The [finite models](../tla/README.md) check individual contracts.
`BootTrust` assumes protected storage in its installation model.
`Authorization` models direct policy tickets. `NamePublication` covers
publication classes and death watches. They leave the complete two-hop
descriptor delegation to separate integration testing. `ClusterIngress`
starts at committed state. `DeploymentControl`, `PrincipalBacking` and
`DmaOperation` model specific ownership transitions. None of these models
establishes hardware behavior, end-to-end availability or secure deployment.

The review uses the system-level perspective of
[NIST SP 800-160 Vol. 1 Rev. 1](https://csrc.nist.gov/pubs/sp/800/160/v1/r1/final),
the protection, detection and recovery objectives of
[NIST SP 800-193](https://csrc.nist.gov/pubs/sp/800/193/final) and the distinction
between location and identity in
[NIST SP 800-207](https://csrc.nist.gov/pubs/sp/800/207/final).
The implementation claims above come from Knytos source and contracts.
