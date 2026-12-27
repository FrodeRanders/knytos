# Authorization and capability issuance

Knytos controls access when issuing a connection. The local name service
(`ns`) hosts both the catalog of active services and the policy engine.
Callers reach it through different authorities. The kernel enforces the
resulting connection rights on use.

| Path | Who decides | Scope of a policy change |
| --- | --- | --- |
| Public bootstrap lookup | `ns` limits lookup to public registrations. | A policy-published entry is unavailable through this path, including to a deferred caller. |
| Direct authorized lookup | `ns` checks the caller's exact principal rule, requested rights and live service ceiling. | A local rule update affects new decisions and invalidates outstanding tickets under the previous version. |
| Scoped application acquisition | [`grantctl`](../reference/capability-grant-controller.md) checks the admitted descriptor for the caller. `ns` checks the administrator role and live service ceiling. | The descriptor is fixed for the launch. Editing a local subject rule leaves that descriptor in force. |

None of these policy edits retracts a delivered connection. See
[revocation semantics](#revocation-semantics) and the
[system trust boundaries](security.md).

## What exists today

The following properties hold at the local IPC boundary.

- Every IPC receive uses one authenticated twelve-register ABI, identifying
  the immediate sender with the kernel-captured exact address-space generation,
  stable principal and role bits. There is no metadata-free receive fallback.
- Connections carry `SEND`, `CALL`, and `MINT_CONNECTION` rights.
- Delegation can attenuate a connection to `SEND | CALL`.
- The local and distributed name catalogs retain service generations and fence
  stale lifecycle operations.

Public bootstrap naming cannot resolve or replace a policy-published
entry. Unsupported bearer-key opcodes 5 and 6 reject without decoding
request data.

The kernel can recycle an address-space ID (ASID). The loader therefore
derives a stable `PrincipalId` from the authenticated artifact name and binds
it to the active `(ASID, generation)` in a kernel-only authority table. The
[loader](../../crates/catten/src/service/loader.rs) assigns both
`POLICY_ADMIN` and `SERVICE_MANAGER` to an administration artifact. The
[bundle policy](../../crates/knytos-services/artifact-policy.tsv) assigns
that class to `grantctl`, `clusterctl` and `servicemgr`. A role check and
possession of a connection are separate requirements. Internally, `ns`
bootstraps its own policy identity with both roles.

The [policy engine](../../crates/knytos-authorization/src/lib.rs) implements
generation-aware domain identity, separate role checks, default-deny exact-match
rules, versioned policy replacement, service-generation fencing, rights
attenuation, and subject-bound single-use decisions. Every collection and
service identifier has an explicit configured bound and fails closed at
capacity. Domain bindings are the one exception: at capacity the oldest
occupancy is retired, because any live domain is re-provisioned from its next
kernel-authenticated envelope before it is authorized.

Service generations stop at `i64::MAX`, matching the positive NS result and
retirement-record range. Exhaustion rejects before policy mutation and preserves
active bindings and tombstones. The [NS publication review](../reports/audits/2026-10-18-name-publication-model.md)
checks that boundary alongside publication classes and death-watch ownership.

The local `ns` service now hosts this engine. `OP_REGISTER_AUTHORIZED` requires
the kernel-authenticated service-manager role, `OP_SET_POLICY` requires the
policy-administrator role, and `OP_LOOKUP_AUTHORIZED` performs a default-deny
decision followed by an attenuated connection delegation. The caller cannot
supply or override its identity in request bytes. Deferred lookups retain the
same exact `DomainIdentity`, and stale ASID generations are rejected rather
than being rebound. `OP_UNREGISTER` requires the service-manager role.
`OP_UNREGISTER_GENERATION` is restricted to the stable principal recorded when
the registration was created, or a service-manager caller, so ordinary clients
cannot retire names they did not publish. Public bootstrap registration (`OP_REGISTER`/`OP_REGISTER_NAMED`)
may only replace an active entry
created by the same stable principal, and it can never displace an entry
published through the authorized opcode. A service that self-registers through
the public bootstrap path therefore cannot be hijacked by another domain, while
authorized publications stay authoritative.

The local authorization audit is a 256-entry volatile FIFO. Sequence
exhaustion blocks audited issuance. Only policy administrators may read
`OP_AUTH_AUDIT`. In the descriptor path `policy_version = 0` means that
no mutable subject rule participated. An `Issued` entry here records the
name-service delegation to the controller. Establishing application delivery
requires a separate observation of the controller's reply. The distributed
catalog replicates neither the local rules nor these audit records.

## Direct lookup contract

The rule grants a principal selected rights on one service.

```text
allow PrincipalId ServiceId {SEND, CALL}
```

The engine combines a subject rule with a service binding.

```text
PolicyRule {
    subject: PrincipalId,
    service: ServiceId,
    allowed_rights: Rights,
    version: u64,
}

ServiceBinding {
    service: ServiceId,
    generation: u64,
    maximum_delegable_rights: Rights,
}
```

A direct lookup requests an explicit set of rights. Each of the following
bounds applies independently.

```text
issued_rights <= requested_rights
issued_rights <= policy.allowed_rights
issued_rights <= binding.maximum_delegable_rights
```

The service checks policy administration and authorized publication against
the respective roles on the authenticated caller. A connection to `ns` alone
confers neither role.

### Co-located implementation

`ns` owns a `PolicyStore` alongside its catalog. An authorized lookup performs
these logical steps as one serialized operation:

1. Take the kernel-authenticated sender generation, principal, and roles from
   the IPC envelope.
2. Synchronize the exact address-space lifetime into the bounded identity map.
3. Read the active service binding and its generation.
4. Evaluate the current subject/service rule and requested rights.
5. Delegate a connection attenuated to the approved rights and bound to that
   service generation.
6. Record the subject, service generation, policy version, rights, and result
   in a bounded audit stream.

This path does not need a transferable token. The TLA+ model separates policy
decision from redemption so that it also covers interleaving and the possible
future split-service design. In a co-located implementation those two actions
are one linearization point.

### Split service later

If policy evaluation later moves into a separate process or replicated state
machine, its decision must be an unforgeable, single-use grant bound to:

- the authenticated subject;
- the service identity and current generation;
- the exact rights approved;
- the policy version;
- a unique nonce or grant ID; and
- an expiry or bounded redemption lifetime if grants can leave one node.

The resolver must revalidate the subject, service generation, and policy
version when redeeming the grant. A policy update or service replacement then
invalidates every unredeemed grant from the older version. Raft agreement can
make policy state consistent, but agreement alone does not authorize the
caller that proposed a mutation.

## Revocation semantics

Direct lookup provides **prospective revocation** within the policy store.
New decisions use the current rule. A rule change invalidates unredeemed
tickets under the previous version. A ticket tied to an old publication
cannot be redeemed against the replacement.

Already delegated connections follow endpoint lifetime. Changing the
descriptor requires a new signed deployment and reconciliation of running
instances. Publishing a new service generation alone cannot certify closure
of an old endpoint or cancellation of its accepted work.

Hard revocation needs a different authority shape. Practical choices are:

- close the old endpoint, revoking all of its connections;
- delegate a connection to a revocable proxy/session gate rather than directly
  to the service; or
- add a kernel-supported lease or revocation object checked on use.

The proxy approach is the least invasive place to experiment with selective
revocation, but it adds a data-path dependency and should receive its own TLA+
model before being treated as a safety mechanism.

## TLA+ model

[`Authorization.tla`](../tla/Authorization.tla) models the
target issuance protocol. It includes authenticated policy and publication
roles, versioned subject/service rules, generation-fenced service bindings,
rights attenuation, single-use decisions, capability close, and the fact that
already issued capabilities survive later policy changes.

The safe model checks that:

- only policy administrators mutate rules;
- only service managers publish or replace bindings;
- every decision was within the rule and service ceiling at issue time;
- redemption uses the same principal, current policy version, and current
  service generation;
- issued rights do not exceed the decision or the rights allowed at redemption;
  and
- one decision cannot create two capabilities.

Five negative configurations deliberately omit one fence each. TLC must find
counterexamples for unauthorized policy mutation, cross-principal redemption,
stale policy redemption, stale service-generation redemption, and rights
amplification.

The model covers the policy-ticket path. The two-hop descriptor check,
temporary mint authority and final reply in `grantctl` need separate evidence.
Artifact verification and principal provisioning happen below the model
boundary. Durable audit retention, policy-language parsing,
distributed policy consistency, availability, and hard revocation remain
outside this first model and are not implicit claims.

## Remaining implementation sequence

1. Specify the issuance path for each service. Keep direct principal rules
   and descriptor-based grants distinct from public bootstrap naming.
2. Persist or replicate policy and audit state with generation/version fencing;
   Raft agreement must not replace caller authentication.
3. Separate administration and service-management assignments when deployment
   policy needs finer privilege than the current administration artifact class.
4. Only split the policy service after the grant format, replay defense,
   revision fencing, and failure behavior have tests corresponding to the TLA+
   actions.
5. Model a revocable proxy or lease separately before promising selective hard
   revocation.

The engine's host tests run through `scripts/run-host-tests.sh`; the repository
test split and the rule for extracting target-independent service logic are
documented in [the testing guide](../guides/testing.md).
