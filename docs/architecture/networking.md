# Knytos Networking Architecture
## Native Capability-Based Distributed Services

**Status:** Architectural Proposal
**Audience:** Knytos/Sitas developers and Codex
**Author:** ChatGPT (based on Knytos design discussions)
**Purpose:** Define the long-term networking philosophy for Knytos and provide implementation guidance for future development.

---

# 1. Overview

In Knytos, we are exploring how networking can fit the same message-passing
and capability model as local services.

We want applications to invoke local and remote services through a common
capability-based interface. Remote calls still have different costs and failure
conditions; the interface needs to make those visible.

TCP/IP remains available for communication with other systems.

The native networking path is built around:

- Ethernet frame transport
- reliable message passing
- capability-based service invocation
- distributed object references
- transparent service discovery

This follows the choices we are already exploring in Knytos:

- message passing
- capability-based security
- zero-copy communication
- ownership transfer of memory
- transport independence
- distributed systems

---

# 2. Motivation

Most operating systems inherit their networking model from UNIX.

Applications typically perform:

```text
socket()
connect()
send()
recv()
close()
```

The socket interface exposes:

- IP addresses
- ports
- byte streams
- connection-oriented communication

We want to explore a service interface suited to:

- microkernels
- distributed operating systems
- capability-based security
- enterprise service architectures
- message-oriented systems

Knytos is not attempting to replace TCP/IP on the Internet.

Instead, it asks a different question:

> **If we designed a distributed operating system today, would sockets still be our fundamental abstraction?**

The answer proposed here is **no**.

---

# 3. Design Goals

Knytos networking should satisfy the following principles.

## 3.1 Unified IPC

Local communication and remote communication should use the same programming model.

Applications should not care whether a service resides:

- inside the same process
- inside another process
- on another machine

---

## 3.2 Capability-Oriented

Services are identified by capabilities rather than addresses.

Instead of

```text
10.2.3.17:443
```

applications receive

```text
Capability<PayrollService>
```

---

## 3.3 Message-Oriented

The native abstraction is a message.

Not a byte stream.

Messages have:

- identity
- ownership
- metadata
- boundaries

---

## 3.4 Transport Independence

Applications should not depend upon:

- VirtIO
- Ethernet
- WiFi
- RDMA
- TCP/IP

The transport is an implementation detail.

---

## 3.5 Zero-Copy

Whenever practical:

- pages are transferred
- ownership changes
- copying is avoided

---

## 3.6 Compatibility

TCP/IP remains fully supported.

It is simply not the native API.

---

# 4. Historical Perspective

The Internet won.

That does **not** mean TCP/IP was the only interesting architecture.

Several operating systems and network architectures explored very different ideas.

## Xerox XNS

Introduced:

- service discovery
- RPC
- distributed naming

Many later systems borrowed heavily from XNS.

---

## DECnet

Focused on:

- remote processes
- cluster communication
- distributed services

rather than sockets.

---

## AppleTalk

Applications discovered services rather than hosts.

Examples:

```
LaserWriter
Payroll
Accounting
```

instead of

```
192.168.1.42
```

---

## Banyan VINES

Introduced directory-oriented networking where services were primary citizens.

---

## Amoeba

Perhaps the closest historical relative.

Everything was based upon:

- capabilities
- RPC
- distributed objects

Networking transported RPC messages rather than streams.

---

## Plan 9

Introduced:

- 9P protocol
- distributed namespaces

Networking became another filesystem.

---

## Inferno

Extended Plan 9 ideas.

Everything communicated using Styx (9P).

---

## Barrelfish

Built around message passing.

Networking was viewed as another transport.

---

These systems demonstrate an important lesson:

> **Networking need not revolve around sockets.**

---

# 5. Ethernet is Not TCP/IP

Ethernet provides:

- addressing (MAC)
- frame transport
- multicast
- MTU
- CRC

Nothing more.

```
VirtIO
    │
Ethernet Frames
```

IP is simply one protocol that runs on Ethernet.

Others include:

- ARP
- LLDP
- AppleTalk
- IPX
- EtherCAT
- custom protocols

Knytos therefore treats Ethernet as a **generic frame transport** rather
than as "IP networking."

---

# 6. Proposed Layering

The native Knytos networking stack becomes:

```
Applications
        │
Capability Invocation
        │
Distributed Objects
        │
       RPC
        │
Reliable Message Layer
        │
Ethernet Frame Transport
        │
VirtIO / NIC Driver
```

Each layer has a single responsibility.

---

## Ethernet Layer

Responsible for:

- transmitting frames
- receiving frames
- multicast
- MTU handling

Knows nothing about:

- IP
- TCP
- RPC
- services

---

## Reliable Message Layer

Provides:

- sequencing
- acknowledgements
- retransmission
- fragmentation
- congestion control
- batching

This layer exports **messages** rather than streams.

Fragmentation is implemented: a message larger than one frame's payload (1454
bytes in wire protocol v3) is split across frames that share the message's
sequence number. Each data frame carries a 32-bit total message length; each
fragment additionally carries a 32-bit byte offset and a
`FLAG_FRAG`/`FLAG_MORE` pair. The receiver validates the advertised bounds and
reassembles contiguous fragments of the expected message before delivering one
message.

The 32-bit fields deliberately separate representation from policy. The
initial application-level ceiling is `relmsg::MAX_MSG` (1 MiB), limiting
allocation, retained retransmission data, and head-of-line blocking without
requiring another wire revision when experience supports raising it. The IPC
boundary likewise uses a typed 16-byte v3 envelope (`magic`, `u32` payload
length, peer MAC) in the transferred memory object; address and length are no
longer packed into a 48+16-bit scalar. Per-frame payload length remains `u16`
because it describes at most one Ethernet frame.

Wire protocol v3 also carries a 64-bit sender-session identifier. `FLAG_SYN`
asserts that session on data and acknowledgement frames. A receiver accepts
only a strictly newer session when resetting its receive sequence, allowing
one relmsg service to restart without requiring its peer to restart while
rejecting delayed older sessions. Receive queues, aggregate queued bytes,
aggregate reassembly bytes, fragment counts, and aggregate outbound bytes are
bounded. When the delivery queue is full, the receiver withholds sequence
advancement and acknowledgement so normal retransmission supplies
backpressure. An incomplete fragmented message does not generate one useless
cumulative ACK per fragment, and the retransmission grace scales with retained
fragment count up to a fixed cap; one-frame RPCs retain the 200 ms retry.
Transport remains one message in flight per peer and retains its fragments for
retransmission; large streaming data should therefore use a
streaming or object-store protocol rather than treating the 32-bit width as a
recommended message size.

---

## RPC Layer

Provides:

- request/reply
- asynchronous invocation
- object references
- serialization

Current implementation status: DNS v4 provides a narrow scalar remote-call
prototype rather than general capability RPC. Its request identity is caller
node, caller DNS-session generation, and call ID; replies must arrive from the
expected peer. At most 64 calls may be outstanding, a five-second deadline
returns `ERR_UNCERTAIN` (because execution may already have happened), and a
128-result receiver cache suppresses re-execution of duplicate identities
within that window. The replicated catalog binds each owner to a monotonically
advancing service generation, and remote calls carry and verify that generation
before execution. The protocol does not yet serialize or delegate object
capabilities across machines.

Client invocation now moves one mandatory `CDNSCL01` frame carrying the complete
1..=256-byte service name, opcode and signed argument, with exact lengths.
Retired packed-name/12-byte calls reject. The local lookup/invocation operation
owns its pending calls and connection and binds both reply phases to the DNS CQ.
One kernel-monotonic deadline starts before decoding/routing; accepted work that
loses reply binding returns uncertainty without replay. See
[local invocation](../reference/dns-local-invocation.md) for remaining adapter gaps.

Publication is also generation-fenced and two-phase. A replicated `prepare`
allocates the next generation but is not visible to lookup or call routing.
Only after the owning node has successfully installed the local endpoint does
a replicated `activate(name, generation)` make it visible. Failed activation
therefore leaves an inactive tombstone instead of a catalog entry pointing at
no service. Explicit unregistration is fenced by both owning node and
distributed generation; after that tombstone commits, removal from the local
name service is separately fenced by the local generation observed before the
proposal. A delayed request therefore cannot remove a replacement. Automatic replicated endpoint-death retraction uses the exact recorded owner
and generation. Node-local observation/retirement now uses the mandatory
CNSGEN01 full-name record under NS interface 2 and an owned CQ-bound cleanup
operation. DNS lookup grants no retirement authority over another registrar's
binding; dead third-party entries still need an NS producer or explicit
delegation. See [generation operations](../reference/name-service-generations.md).

Lookup and call routing are linearizable on the implemented two-voter path:
followers do not consult their local catalog for these operations. They send a
correlated query to the known leader, which answers only after Graft's
quorum-contact read barrier succeeds. Catalog/status dumps remain explicitly
diagnostic local observations. Raft time is driven by a persistent detached
timer completion, so continuous endpoint traffic cannot indefinitely extend a
leader's read lease.

---

## Distributed Objects

Transforms RPC into object invocation.

Applications simply invoke capabilities.

---

# 7. Native Programming Model

Traditional networking:

```text
socket()
connect()
send()
recv()
```

Knytos:

```rust
let payroll = lookup("Payroll");

payroll.call(
    "calculate_salary",
    employee
);
```

The runtime handles:

- routing
- fragmentation
- retries
- encryption
- authentication

Applications never manipulate sockets.

---

# 8. Service Discovery

Traditional systems:

```
 DNS
  │
Host
  │
Port
```

Knytos:

```
Capability Directory
        │
  Service Name
        │
   Capability
```

Applications locate:

```
Payroll
Identity
Storage
Logging
Notification
```

rather than machines.

**Implemented node scope.** Knytos starts one userspace name-service
process per node. The supervisor retains the registry endpoint and delegates
an attenuated connection to each application or service that needs discovery.
Raft peers, the service manager, drivers, and their clients therefore observe
the same node-local registry. Adding a registration does not create another
name-service process. Private registries are reserved for deliberately
isolated namespaces.

---

# 9. Message-Oriented Networking

TCP provides byte streams.

Knytos instead uses discrete messages.

Advantages:

- natural IPC integration
- explicit ownership
- batching
- zero-copy
- simpler scheduling

Example:

```
Message
├── Header
├── Metadata
├── Payload
└── Capabilities
```

Messages become first-class operating system objects.

---

# 10. Reliability Without Streams

Reliable communication does **not** require TCP.

Instead:

- acknowledgements
- sequencing
- retransmission
- flow control
- congestion control

can all exist independently.

The abstraction exported remains:

```
Reliable Message
```

rather than

```
Infinite Byte Stream
```

---

# 11. Capability-Oriented Security

Traditional networking authorizes using:

- IP addresses
- ports
- TLS certificates
- ACLs

Knytos instead authorizes capabilities.

Example:

```
Capability<Payroll>
```

contains authority.

Applications cannot fabricate capabilities.

Advantages:

- least privilege
- natural sandboxing
- no ambient authority

---

# 12. VirtIO Integration

VirtIO is merely one implementation.

```
 QEMU
   │
VirtIO
   │
Ethernet Driver
   │
Frame Transport
```

The remainder of the networking stack remains unchanged.

Future drivers:

- Intel E1000
- Realtek
- USB Ethernet
- RDMA
- loopback

all expose the same interface.

---

# 13. Transport Independence

The architecture intentionally separates:

```
Transport
```

from

```
Communication Model
```

Therefore the message layer can run over:

- Ethernet
- shared memory
- loopback
- RDMA
- PCIe
- InfiniBand
- future transports

without affecting applications.

---

# 14. Compatibility Layer

TCP/IP remains available.

It simply becomes another operating system service.

```
              TCP/IP Service
                     │
         ┌───────────┴───────────┐
         │ Capability RPC Layer  │
         └───────────┬───────────┘
                     │
          Reliable Message Layer
                     │
            Ethernet Transport
```

Native services are reached through capabilities. The TCP/IP service provides
socket-based communication where applications need it.

> **Implementation note.** The TCP/IP service is implemented as a userspace
> `tcpip` binary: the smoltcp stack runs through the frame demultiplexer
> (the frouter routes IPv4 `0x0800` and ARP `0x0806` to it) and exposes a
> socket-API protocol (`OP_SOCKET`/`OP_CONNECT`/`OP_BIND`/`OP_LISTEN`/
> `OP_ACCEPT`/`OP_SEND`/`OP_RECV`/`OP_CLOSE`). Rather than riding the
> reliable-message layer, it sits directly on the Ethernet frame transport
> as one more frouter consumer — consistent with "TCP/IP is an
> interoperability service", not the native model. The `httpd` keyhole
> serves observable state over it. Both are ordinary boot services;
> Development runners provision HTTPS and host forwarding by default;
> `--http-test` adds response validation and opt-in phase traces.
> Receive and status calls move one writable 4096-byte caller-supplied memory
> object into TCP/IP and return that same backing with the reply. Retention
> stays charged to its original allocating generation; TCP/IP never allocates
> reply pages for these operations. Missing or oversized buffers reject. The
> pending receive owns the request, buffer and transient mapping together, and
> ends mapping access before cancellation/reply. See the
> [caller-buffer audit follow-up](../reports/audits/2026-10-10-security-tcpip-caller-buffers.md)
> for limits and execution evidence.
> Scalar-call admission reports exact IPC errors. HTTP keeps its existing
> `OwnedSocket` listener on `QUEUE_FULL` and checks shutdown between retries;
> an accepted call is observed once. Socket close bounds queue-full submission
> retries to one 1000 ms deadline before the existing best-effort fallback.
> Request deadlines and queue capacity are unchanged. The
> [HTTP progress follow-up](../reports/audits/2026-10-10-security-http-progress.md)
> records the previously acknowledged-but-unserved requests and scoped pressure
> validation; broader flood fairness remains open.
> Deployment ingress uses the same owned listener preparation and retains its
> listener through queue-full accept rejection. Its bounded request storage
> grows fallibly and transfers completed POST backing without a second body
> allocation. Framing/allocation rejection has static 400/503 responses;
> the existing five-second header and thirty-second total deadlines remain.
> Shared node-identity initialization writes only after exact successful
> object creation; a losing creator waits for complete owner publication without
> weakening shared-read ownership. Scoped readiness observes namespace generation
> metadata without receiving invocation authority; legacy lookups stay denied.
> The bootstrap catalogue admits a bounded 32 KiB verification stack through its
> existing account. Signed upload/release/pull/launch/readiness and separate
> failed-run evidence are in the
> [deployment ingress follow-up](../reports/audits/2026-10-11-security-deployment-ingress.md).
> NIC and frame-router publication now retains the same owned endpoint through
> delegated queue-full rejection, with a 1000 ms submission retry budget.
> Accepted calls are observed once. NIC startup publishes its first failure
> category/detail; the earlier AMD exit remains unattributed. Explicit NIC
> endpoint close returns any rejected owner for terminal retention. See the
> [network publication evidence](../reports/audits/2026-10-12-security-network-publication.md).
> TCP/IP, time, cluster control, reliable messaging and discovery now use that
> same admission policy. Accepted registration observation has a separate
> five-second deadline; timeout cancels the pending owner without replay and
> does not establish that remote publication never happened. Discovery and
> reliable messaging retain typed endpoint owners throughout their reactors.
> General dependency/controller progress remains separate. See the
> [deadline follow-up](../reports/audits/2026-10-12-security-publication-deadlines.md).

---

# 15. Relationship to IPC

The networking model is intentionally identical to local IPC.

```
Application
      │
Capability Invocation
      │
     IPC
      │
─────────────┬──────────────
             │
     Local Destination
             │
     Shared Memory IPC

             or

     Remote Destination
             │
     Reliable Messages
             │
         Ethernet
```

From the application's perspective:

there is no difference.

This is one of the primary architectural goals of Knytos.

---

# 16. Zero-Copy Communication

Knytos already explores page ownership transfer.

Networking naturally extends this concept.

Receive path:

```
VirtIO RX Buffer
        │
      Driver
        │
Ownership Transfer
        │
  Message Layer
        │
   Application
```

Once processing completes:

```
Application
      │
Return Ownership
      │
Driver RX Pool
```

No copying is required.

---

# 17. Future Extensions

The same message layer can support:

- publish/subscribe
- distributed actors
- replicated services
- distributed scheduling
- cluster messaging
- distributed object references

without modifying the underlying transport.

---

# 18. Raft Consensus as a Capability Service

The reliable message layer, RPC layer, and capability-based service
invocation described above are the building blocks of a **generic,
transport-agnostic Raft consensus service** — a replicated state
machine exported as a native Knytos IPC endpoint.

> **Implementation status.** The Raft core, transport traits, shared protobuf
> wire format, joint-consensus membership model, snapshot membership recovery,
> and service binary all compile and load as EL0 services.
> A two-node cluster in one Knytos instance repeatedly elects one
> leader over local endpoint IPC on four-LP QEMU/HVF. Election timers use
> completion events, and verifier/test domains terminate rather than polling
> forever; the settled system reaches the idle/WFI path. A separate
> single-voter test requires the NVMe-backed object store, restarts the Raft
> process, and verifies that its recovered term advances. In the networked service set, the frame router
> demultiplexes direct Raft RPCs to `dns`. Join and catalog traffic use
> `relmsg`. Both paths rely on the same isolated network. See
> [cluster trust](security.md#cluster-traffic).

| Capability | Status |
|---|---|
| Raft core (leader election, log replication, commit/apply) | DNS-owned two-node cluster boot-validated; shared Graft quorum, learner, joint-consensus, read-barrier, and snapshot semantics implemented; broader fault injection remains incomplete |
| Operational transport | DNS uses direct Ethernet for Raft RPCs and relmsg for join and catalog relays. Discovery supplies MAC routes. |
| Election/heartbeat clock | Detached timer completion plus an independent bounded completion-queue wait watchdog; no spin-polling loop |
| Protobuf RPCs over endpoint IPC | Shared `raft.proto` VoteRequest/AppendEntries/InstallSnapshot payloads move in memory capabilities; exact lengths use the scalar argument |
| RPC batching | [`MAX_RPC_PAYLOAD`](../../crates/knytos-services/src/relmsg_transport.rs) bounds the body by the smaller of the two transports, including direct frame overhead within a 4 KiB memory object. |
| Durable state/log (survives process restart) | NVMe object-store backend implemented; term recovery boot-validated for one restarted voter; persistent objects are not limited to 4 KiB |
| Cross-machine Raft | The frame router delivers direct RPCs to the DNS-owned Raft node. |
| Distributed name service and membership | `dns` runs the Graft node and `CatalogMachine`. Membership, registrations, deployments, keys and cluster events share its durable log |

```
┌──────────────────────────────────────────────┐
│               DNS EL0 process               │
│  one durable RaftNode + CatalogMachine       │
│  DNS endpoint + raft-{id} admin/status face  │
│  membership, names, deployments, events      │
└──────────────────┬───────────────────────────┘
                   │ tagged Raft/DNS messages
┌──────────────────▼───────────────────────────┐
│      Direct Raft / relmsg via NIC driver      │
└──────────────────────────────────────────────┘
```

## 18.1 Architectural fit

| Raft concern | Knytos primitive | Status |
|---|---|---|
| Peer discovery and admission | Ethernet discovery service + replicated join | Implemented: discovery supplies identity/MAC routes; only `JOIN`/joint/finalize commands grant voter authority |
| Inter-node RPC | Direct Ethernet via node-local NIC IPC | Shared protobuf vote, append and snapshot RPCs |
| Election/heartbeat clock | Detached timer + bounded `CQ_WAIT_CHECKED` timeout | Implemented as two wake paths: the CQ timeout remains an independent watchdog if the detached completion is delayed or lost |
| Durable state/log | Object store over block protocol | Required/optional disk policies implemented; single-voter term recovery survives process restart |
| Client command submission | Capability-based endpoint call | DNS submits catalog, deployment, key, event, and membership commands through its own Raft node; lookup and call-routing queries are forwarded to the leader |
| Linearizable reads | Reply tokens + read barrier | Implemented for DNS lookup and call routing: followers forward correlated queries and the leader requires recent quorum contact; two-guest follower access is boot-validated |
| Membership changes | Replicated internal commands + discovery-bridged admission | `JOIN`, `JOINT`, and `FINALIZE` semantics and the clusterctl/discovery admission path are implemented and two-guest boot-validated; loss, partition, restart, and three-voter fault testing remain incomplete |

The precise correspondence with the general Graft implementation and the
intentional platform substitutions are recorded in
[Graft Conformance in Knytos](../reference/raft-conformance.md).

## 18.2 Why we use this interface for Raft

**Communication authority.** Local clients require an endpoint capability.
[`dns`](../../crates/knytos-services/src/bin/dns.rs) uses a local NIC
connection for direct Raft frames and a connection to `relmsg` for join
and catalog messages. Kernel capabilities stay local. An enrolled node
identity and an authenticated channel are separate requirements for a
production peer.

**Transport abstraction.** The `RaftTransport` trait supports the local
IPC fixture and the networked DNS service. The network adapter encodes
the peer RPC in a buffer and moves that buffer through local IPC to the
transmitting service. The remote node has its own memory and authority.

**Failure isolation (partly implemented).** Each local DNS/Raft owner runs in
its own protection domain, and generic service/UART lifecycle tests validate
generation changes and stale-connection failure. A separate, network-disabled
Raft storage fixture validates term recovery across explicit process teardown and restart.
Automatic supervisor restart and durable recovery inside a live quorum
remain separate qualification work. The three-node ingress fixture checks
continued service after loss of a leader and ingress owner.

## 18.3 Distributed name service

> **Status: implemented.** The `dns` service owns the Graft node and runs the
> `CatalogMachine` with the hybrid peer transport. Two guests on a stream
> Ethernet segment elect a leader, replicate leader-committed
> `name -> {node, generation}`
> registrations, and serve remote invocation (`dns::OP_CALL`) through the
> catalog. Membership and catalog operations use this same durable log; the
> generic `raft.elf` is retained only as a network-disabled storage fixture.

Remote invocation does not synchronously enter an arbitrary local service
from the DNS/Raft reactor. Local lookup and the eventual service call are
bounded pending operations advanced on later reactor turns. A failed or slow
service therefore cannot stop heartbeats, prevent relmsg receive draining, or
fill the peer queue; callers receive a bounded error (and `ERR_UNCERTAIN` once
execution may have begun). Duplicate remote calls are suppressed while the
local operation is pending and retained in the acknowledged-result window
after it completes.

The node-local `ns` owns connections, policy and the local publication
registry. The distributed `dns` catalog replicates service locations and
generations. A catalog lookup alone cannot authorize administration or
retirement.

Authorization uses the local principal and rights checks. Catalog replication
grants no namespace administration authority.

Each owning DNS process retains a kernel completion watch on the local service
connection. Endpoint closure signals that completion; the raw watch/CQ
qualification remains separate. The owner then proposes an
owner-and-generation-fenced tombstone locally when it is leader, or sends a
correlated retraction to the known leader. The current peer/MAC and session
checks do not cryptographically authenticate that peer. Retraction is idempotent and
retried at low frequency across leadership changes; it cannot remove a
replacement generation.

DNS registration resolves the full name through a memory-carried try-lookup
RPC to the node-local registry, retaining its PendingCall until completion.
If that name denotes a local service, DNS retains the returned `CALL` connection
for routing and death observation without granting the registering caller
connection-minting authority. A name with no local endpoint now rejects before a
leader proposal; catalog-only markers use
the explicit memory-carried `OP_EVENT_FIRE` operation. Registration phases retain
owned connections/reply authority, and use full-name memory-carried lookup and
publication. Follower relays use the [current correlated
contract](../reference/dns-registration-relay.md), retaining exact source, session,
request and generation fences.

[`RelmsgRaftTransport::drain_outbound`](../../crates/knytos-services/src/relmsg_transport.rs)
serializes queued sends per peer before selecting the transport. It sends
votes, append requests, snapshot transfers and their replies through the
configured direct NIC path. Join and application messages travel through
`relmsg`. A send completion is distinct from the peer's Raft response.

Kernel capability identifiers and endpoint objects are local to one machine
and must not be placed in the Raft log. Replicated registrations instead
contain a stable service name, owning node identity, routable service identity,
generation, and policy metadata. A lookup at the owning node can return a
delegated local connection directly; a lookup at another node must construct
or reuse a local proxy connection backed by the reliable message layer.

Locally, those identifiers come from one authoritative per-address-space
tagged object-capability namespace shared by IPC, memory, completion, device,
and mailbox objects. The table entry's object-family tag catches category
mistakes; possession is validated against the table and remains machine-local. A future
remote proxy capability must therefore name a local proxy object in this same
table rather than treating a remote integer as authority.

The Raft core remains **generic**, but Knytos deliberately chooses one
operational state-machine owner: DNS. Its catalog and cluster membership are
not separate Raft groups. Other future replicated facilities should extend or
compose with this cluster state rather than silently creating another
Knytos membership log.

## 18.4 Cluster bootstrap and seed discovery

A fresh DNS node discovers candidate peers on its Ethernet segment.
The route and joining decisions below assume an isolated development network.

### Ethernet discovery and deterministic admission (current)

Discovery probes and responses use one complete version-1 advertisement:
node identity, service name, cluster role and Raft/leader IDs. The header
declares its exact length; old zero-length headers and omitted/truncated
cluster fields reject before peer learning or response. Ethernet padding
cannot substitute for missing fields. All nodes must rebuild together; see
the [wire contract](../reference/discovery-protocol.md).

The operational DNS node starts as a durable singleton. Discovery supplies
identity-to-MAC routes, and only the lexicographically larger fresh singleton
applies to the smaller identity. The joiner persists its selected anchor before
it stops campaigning; the anchor admits it through replicated `JOIN`, joint
consensus, and finalize commands in the DNS-owned log.

### Production enrollment

Discovery supplies reachability. Production requires protected enrollment
and authenticated node sessions before joining or exchanging consensus
traffic. The [security architecture](security.md#cluster-traffic) defines
the affected paths and acceptance requirements. The generic local Raft
fixture's named peers provide no remote identity guarantee.

---

# 19. Comparison

| Traditional UNIX | Knytos |
|-----------------|-------------|
| socket | capability |
| connect | lookup |
| IP address | service |
| port | capability |
| TCP stream | message |
| DNS | capability directory |
| host-centric | service-centric |
| network API | IPC API |
| TCP/IP foundation | message foundation |
| TCP/IP everywhere | TCP/IP compatibility layer |

---

# 20. Guidance for Codex

The following rules should guide future implementation.

## Architecture

- Do not introduce socket APIs into native Knytos components.
- Networking shall extend the IPC model.
- Applications shall invoke capabilities rather than addresses.

## Transport

- Ethernet drivers expose only Ethernet frames.
- Drivers shall have no knowledge of IP or TCP.
- Drivers shall support ownership transfer of packet buffers whenever possible.

## Message Layer

- Export reliable messages rather than streams.
- Preserve message boundaries.
- Support zero-copy ownership transfer.
- Support batching.

## RPC

- RPC shall build upon the message layer.
- Services shall be capability-based.
- Discovery shall be service-oriented rather than host-oriented.

## Compatibility

- TCP/IP shall be implemented as an operating system service.
- Native Knytos components shall not depend upon sockets.
- Existing POSIX software shall continue to function through the compatibility subsystem.

## Long-Term Vision

The networking subsystem shall disappear as a distinct programming model.

Applications should simply communicate with capabilities.

Whether the recipient is:

- another thread,
- another process,
- another machine,

shall be transparent.

The operating system—not the application—determines how communication is transported.

## Replicated Services

Distributed consensus shall be available as a generic capability service.
Raft, built on the reliable message layer, exports a replicated state-machine
abstraction through the same endpoint IPC that local services use.

- The Raft service shall be transport-agnostic: its peer communication uses
  the `RaftTransport` trait, backed by endpoint IPC. Memory-object transfer
  (`Move` semantics) shall replace scalar payloads for log replication once
  the reliable message layer supports frame-sized limits.
- Cluster membership shall be managed through the name service once a node
  has joined. Initial bootstrap requires seed configuration (launch args,
  a pre-shared cluster capability, or Ethernet broadcast discovery — see §18.4).
- The service is generic: a distributed name service, lock service, or
  configuration store are different `StateMachine` implementations on the
  same Raft substrate.
- Timer-driven operations (election timeouts, heartbeat intervals) shall
  use the first-class `submit_timer()` completion primitive rather than
  polling loops.
- Existing single-node services that need consistency across the cluster
  shall be refactored as state machines behind the Raft service rather than
  re-implementing consensus internally.

---

# 21. Architectural Principle

The networking architecture of Knytos can be summarized by a single statement:

> **Remote IPC is local IPC with a different transport.**

Everything else follows from this principle.

TCP/IP remains a valuable interoperability technology.

It simply ceases to define the native architecture of the operating system.

The operating system is fundamentally message-oriented, capability-oriented, and transport-independent.
