# Native code-lifecycle metadata

`--native-code-lifecycle` follows [bounded literal-reference scans](erts-literal-scan.md).
The complete actual `beam_bif_load.c` constructs its upstream literal-release and
purge metadata through `erts_knytos_init_code_lifecycle(limit)`. Preflight requires
fresh startup ownership, a valid limit, completed code storage/BIF/trace metadata,
one actual scheduler layout and no registered progress participants. A once-only
fence precedes mutation; release/acquire publication follows complete construction.
Direct entry to the underlying constructor remains rejected outside that wrapper.

The actual constructor creates the literal-release mutex, empty queue, copy-area
atomic, block index/state, permanent aligned scheduler counter array and wait
export. Each counter pair starts at the upstream value one, representing the
collector's reserved bias; this does not create or register a collector. It then
creates the purge mutex, pending-purge export, empty counts, two default ten-slot
vectors and empty saved-old-code header. Both collector and purger Process
pointers remain NULL; opcodes, module/code publication and managed progress remain
unstarted.

The existing export owner admits one bounded continuation after its original
BIF batch. Only `erts_internal:wait_release_literal_area_switch/1`, then
`erts_code_purger:pending_purge_lambda/3`, may be created. The real staged export
allocator, hash/index ownership and global shared-fun literals remain in use.
Cumulative export/lambda counters keep their original meaning. Both publications
must finish before the continuation closes permanently. General export/stub
creation stays rejected, including startup and worker calls after closure.
Workers reject before reading non-atomic publication fields.

The actual request-limit getter and atomic exchange setter require readiness.
Valid startup/worker exchanges return the previous value. Zero and values above
`ERTS_MAX_PROCESSES` return zero without mutation. This qualifies scalar metadata,
not live system-request admission, queueing or scheduler policy.

Startup-only snapshots observe completed prefixes without acquiring constructor
locks. Separate literal/purge phases distinguish accepted mutexes, array/counter
initialization and assigned exports; no uninitialized vector elements are read.
Snapshots and empty state provide neither cleanup nor retry authority. Worker
snapshot/phase access rejects without changing its output; readiness and the
atomic limit accessor are the supported worker observations.

One runtime-lifetime graph retains accepted locks, aligned backing, export blobs,
shared literals, staging/index prefixes and original charges through terminal
rejection. The containing fixture retains pending timer, worker/event/TSE and
exact-join borrows too. Failure runs no partial destructor or replay. Normal exact
join ends worker borrows before existing C plain-backing disposal; this does not
qualify generic mutex/export/literal teardown or physical retirement. Kernel
receipt-owned fixture-domain retirement is a separate boundary.

Active old-code scanning, release blocking/unblocking, literal collection and
pending-purge suspension remain gated before mutation, scheduler access or GC.
Managed purger/collector startup, literal/block-token ownership, active code
loading and reclamation, complete interpreter initialization, first authenticated
BEAM execution and orderly OTP shutdown remain open. INFO `erts.code.lifecycle`
uses common-console severity/log-ID framing; independent capture and file/network
sinks remain open.

[Inactive native-function wrappers](erts-nfunc.md) follow this step, with shared
fresh-owner initialization and bounded native PSD ownership.
