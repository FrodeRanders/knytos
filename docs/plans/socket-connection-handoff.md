# Connection inheritance across application replacement

**Deferred until the Erlang/OTP port is finished**, by user direction on
2026-12-06. This is a retained design idea, not an implemented socket operation
or an Erlang/OTP milestone acceptance gate. No socket handoff prototype or TCP
continuity campaign has been run for this proposal.

## Purpose and current boundary

Allow a replacement application on the same node to inherit selected established
TCP connections while the existing `tcpip` service continues running. The
service owns smoltcp's TCP control blocks, protocol timers and receive/transmit
buffers independently of the client application's lifecycle. Keeping that
service alive could preserve the transport connection without serializing or
restoring smoltcp itself.

Today, this separation does not preserve sockets automatically:

- [`SocketOwner`](../../crates/knytos-services/src/socket_lifetime.rs) identifies
  the exact client ASID, generation and principal. A socket ID grants no access
  on its own.
- [`TcpipState`](../../crates/knytos-services/src/socket_state.rs) authenticates
  operations against that owner and reclaims sockets when that exact owner dies.
  Its per-owner socket/buffer counts currently follow the access owner.
- [`OwnedSocket`](../../crates/knytos-app/src/socket.rs) retains its original
  TCP/IP connection and consumes its lease through explicit close or Drop. It
  has no application-replacement transfer operation.
- The [reference service upgrade](../architecture/live-upgrade.md) transfers
  one application-defined state memory object. It supplies no socket-inheritance
  authority or receipt.

## Proposed first scope

Cooperative replacement of one application on the same node, with a live,
unchanged TCP/IP service and one established plaintext TCP connection. An
authorized upgrade coordinator would hold bounded custody between the old and
replacement clients. The peer would retain the same connection and endpoint
tuple, with a possible pause in application responses.

This does not cover replacement of `tcpip` itself, cross-node relocation,
unplanned client crash recovery, listening sockets, UDP, or automatic TLS-state
transfer. An in-place Erlang code update that retains its existing socket owner
is a separate case and may need no native ownership handoff.

## Required ownership and transition contract

1. Authenticate the old owner, coordinator and replacement using captured exact
   identities and authorized upgrade authority. Bind the operation to the
   particular TCP/IP service lifetime and a nonreused handoff episode. Caller
   supplied names, ASIDs, socket IDs or serialized state cannot grant authority.
   Define this authorization contract before exposing a transfer RPC.
2. Quiesce application I/O and settle or confirm cancellation of every accepted
   send, receive and accept call, including moved memory and reply authority.
   Preserve confirmed send prefixes; an unanswered call may already have queued
   bytes. Neither timeout nor waiter rejection permits replay or early release.
3. Prepare custody, reservations, target admission and result storage before
   fencing the source or publishing a transfer. Move the complete socket lease
   through consuming owners; never serialize a handle and reconstruct ownership.
   Fence late operations and close/Drop attempts from every former holder,
   including when authority later returns to a previously used client identity.
4. Separate access ownership from original resource sponsorship. Retain original
   charges and trusted storage classification through custody, target activation
   and eventual actual release. Define destination usage/admission separately;
   changing `SocketEntry.owner` alone would move today's quota accounting.
5. Keep exactly one custodian while restoring the replacement. Continue normal
   TCP processing within existing buffer limits. Use one monotonic handoff
   deadline, resource readiness notifications and a defined terminal policy for
   coordinator death, expiry or target rejection. Do not exempt abandoned sockets
   from reclamation indefinitely or treat a lost acknowledgement as rollback.
6. Publish target access only after the required state and ownership transition
   is confirmed. Retain phase-correct operation owners through uncertain results;
   provide a way to observe the exact episode without repeating its mutation.
   Application readiness and external side effects need their own recovery rules.

Application checkpoints must also account for parser buffers, partially handled
requests and application protocol state. TLS terminated in the replaced client
needs its own qualified secure state transfer or a retained TLS owner. Preserved
TCP state alone supplies neither application rollback nor exactly-once effects.

## Work to resume after Erlang/OTP

- Specify and review authority, custody, quota and uncertain-result semantics;
  then implement consuming SDK owners and the service protocol together.
- Qualify a real TCP flow across old-client retirement and replacement startup:
  unchanged peer connection, buffered input and unacknowledged output preserved,
  retransmission under packet loss, and bidirectional traffic after activation.
- Test stale identities/selectors, former-holder close, repeated or lost replies,
  expiry, coordinator/target death, pending I/O, quota/storage rejection and
  returned-capability cleanup. Verify that ordinary owner-death reclamation still
  works and original charges end only on actual release.
- Update the applicable existing cleanup owner-family row and living SDK/network
  contracts with the implemented boundary and evidence. Keep model/host tests
  distinct from native application-replacement qualification.
