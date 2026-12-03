# Native inactive function-wrapper ownership

`--native-nfunc` follows [code-lifecycle metadata](erts-code-lifecycle.md).
The complete actual `erl_nfunc_sched.c` and `erl_process.c` qualify allocation,
reuse, replacement and destruction of inactive native-function wrappers on the
actual upstream unpublished Process. No managed scheduler or NIF module is
constructed. The original constructor marks the wrapper unused, but normally
leaves NIF-owner initialization to its first scheduling call. Native preparation
before scheduling requires that owner to be initialized immediately: the shared
constructor now sets `m = NULL` before PSD publication. Other unscheduled fields
and argument capacity remain unspecified until their real producers write them.
This changes shared source behavior; whole nonnative-runtime qualification is
not claimed.

The native getter and constructor validate arity 0 through MAX_ARG before
allocation or reuse. Reuse preserves the same unused wrapper; growth prepares a
replacement before publishing it and freeing the previous allocation. Actual
Process PSD allocation remains lazy. A failure there can retain a complete new
wrapper on the constructor's stack before publication; its borrowed witness is
not release authority. Failure retains that candidate, previous Process/PSD
state, all accepted backing and the main-lock/worker/TSE/join/timer owners through
terminal abort without replay or failing-stack cleanup.

Native replacement and destruction reject active wrappers or NIF ownership
before detachment. Successful unused destruction clears the actual PSD slot
before releasing known plain bytes. Repeated destruction is a no-op and does not
create PSD. The actual inactive rootset and code-range helpers return no roots or
references without reading unscheduled fields. Managed scheduling rejects before
scheduler/register/instruction access. Active wrapper/NIF rejection guards are
source-reviewed; no fabricated active state is used to qualify those paths.

The native empty-process cleanup validates all PSD slots before any existing
fragment/off-heap/lock cleanup. A nonempty PSD rejects with the complete owner
retained. Only an empty PSD on an unpublished, scheduler-free Process may be
detached and freed. Its containing Process and backing must remain exclusive
through cleanup after exact peer joins, with no held Process lock at successful
lock finalization. A pointer/count or empty snapshot is not quiescence. This
extension leaves nonnative cleanup unchanged and adds no live-process, generic
PSD-value, NIF, literal or physical-retirement authority.

A control compiles the complete pinned original provider with three entry-point
renames, retaining its original allocator body. Both real allocator paths poison
only accepted wrapper user bytes. The control observes original NIF-owner bytes
as characters, without interpreting them as a pointer or invoking original NIF
cleanup. It then explicitly repairs that unused field under the real main lock
and consumes the wrapper with the corrected destructor. This is a constructor
initialization counterexample, not original managed-execution or cleanup proof.

INFO `erts.nfunc` and `erts.nfunc.control` use common-console framing. Independent
capture and file/network sinks, active BIF/NIF scheduling, dirty scheduler state,
managed GC/Process publication, full interpreter/BEAM boot and orderly OTP
shutdown remain open. Kernel receipt-owned fixture retirement remains separate
from local plain-byte disposal.
