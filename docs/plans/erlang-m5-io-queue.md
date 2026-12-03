# M5 transactional native binary I/O queues

Select `--native-io-queue` after `--native-value-copy`. Build the complete actual
`erl_io_queue.c` and qualify ordinary normal/driver binary queues, without a
Port, NIF callback, file descriptor, transport or managed scheduler.

## Acceptance

- Strict-compile the complete corrected provider, complete original provider and
  fixture. Link an unwrapped retained consumer without strong imports; five
  provider omissions remove all archive copies before requiring rejection.
- Correct the shared prepend path that publishes no owner/data in normal mode.
  Make append/prepend prepare all copied binaries and vector/capacity storage
  in one owner before publication. Recoverable rejection preserves the accepted
  prefix and caller-owned input; release only unpublished preparation.
- Capture peek-aliased input before queue growth can replace its vector storage.
  Keep five-element preparation inline; use a checked dynamic snapshot above
  that bound. Check byte totals, size/capacity arithmetic and native ordinary
  binary spans before mutation. Keep public layouts unchanged.
- Exercise both binary modes, ordinary/skip/zero-length insertion, both queue
  directions, growth and in-place moves, self-aliased peeks, partial/full drains,
  live reference censuses and consuming clear. A peek expires at mutation;
  empty byte count does not release vector capacity.
- Reject each preparation allocation: snapshot, first/second capacity vector,
  first/second copied binary and capacity after copied owners are accepted.
  Verify original queue/input, zero unpublished owners and one safe fresh retry
  only after confirmed rejection. Include worker rollback/handoff and terminal
  retention of accepted queue work through domain abort.
- Link the complete original provider in two native controls. Observe its null
  prepend backing and inconsistent byte count after partial append rejection,
  without dereferencing invalid payloads or replaying the rejected operation.
- Give all eighteen fixtures their existing signed `time=call` grant. Run the
  focused group and all 376 fixtures plus three controls in a fresh SMP=2 rolling
  guest. Preselect 192 MiB: the preceding 160 MiB campaign left 21381 free
  512-byte blocks. Keep policy, clock age and original deadlines. Verify signed
  images, all stored payloads, exact bitmap and confirmed receipt-owned retirement.

Success emits INFO `erts.ioq`; original-provider controls emit
`erts.ioq.control`. Independent log capture/sinks, iodata conversion, active
Port/NIF dispatch, transport readiness, interpreter/BEAM execution, managed
scheduling and orderly OTP shutdown remain open. See the
[contract](../reference/erts-io-queue.md) and
[qualification](../reports/milestones/2026-12-03-erts-io-queue.md).
