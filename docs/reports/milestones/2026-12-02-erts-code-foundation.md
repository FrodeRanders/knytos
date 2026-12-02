# Native code-table foundation

2026-12-02 (Europe/Stockholm; guest records use UTC), based on `1f2d09d8`
plus source and artifact identities in the
[manifest](../../plans/evidence/erts-code-foundation/summary.json).

Native `erl_init` and signed fixtures now share the next contiguous constructor
prefix: actual debugger setup, code indices and staged fun tables. This follows
the complete post-scheduler core and precedes atom initialization. No scheduler,
managed participant, Erlang process or interpreter loop starts. Qualification uses
the optimized non-JIT jump-table interpreter profile.

## Constructors and retained graph

The debugger's real rwlock is initialized while its flags/PID/reference remain
inactive. Code initialization sets real active/staging indices and outstanding
blocking-barrier count to zero, then constructs both permission mutexes. Their
owners, callbacks and queues are empty; each tail points at its actual first
queue field. No permission is acquired or handed off.

The actual generic fun staging constructor prepares its rwlock and entry-byte
atomic, then three real indexed tables. Each owns an empty hash and its segment
directory, without entry segments or fun objects. Snapshots distinguish completed
hashes from completed directories and read only those prefixes. First/last
allocation controls retain hashes when directory allocation rejects. All three
ready hashes have 1536 bucket slots in total and their actual hash/comparison/
allocator/free callbacks. Actual bucket inspection finds no objects.

The complete upstream interpreter module compiles and supplies its original
unloaded-fun sentinel and opcode-pointer storage. The actual sentinel is inspected;
opcodes remain uninitialized. This uses the real provider rather than replacement
symbols and does not qualify interpreter execution or a whole VM build.

A native worker reads index atomics and table sizes under the real fun-table read
lock, with null scheduler TSD, then joins exactly. Progress and the earlier
scheduler/post-scheduler snapshots remain unchanged. The static experiment owns
arguments, pending timer, worker/events and retained snapshots through confirmed
close/join or terminal abort. There is no partial cleanup, replay, code barrier,
fun insertion or invocation.

| Cases | Qualification boundary |
| --- | --- |
| 330 | Complete prefix, inactive debugger, empty permissions/fun tables, actual sentinel and exact worker join |
| 331–332 | Repeat/worker rejection; retained TSE and exact ASID abort witness |
| 333 | Missing post-scheduler prerequisite rejects before mutation |
| 334–336 | Direct out-of-order debugger, code-index or fun constructor entry rejects |
| 337–339 | Debugger rwlock, second permission mutex and fun rwlock rejection retain earlier accepted state |
| 340–341 | Last fun hash/directory rejection preserves the preceding two indices; directory failure retains the third hash |
| 342 | Managed registration remains rejected after publication |
| 343–344 | First directory/hash rejection distinguishes accepted hash backing from an uncompleted index |

Wrappers inject rejection at actual allocator/mutex status boundaries. These
are constructor-admission controls, not physical heap exhaustion. C/runtime
allocation counters observe the containing heap rather than every ERTS carrier
suballocation. An empty table or null directory provides no cleanup authority.

## Qualification

Complete initialization, debugger, code-index, fun, index and interpreter modules
and the fixture compile with strict warnings. Nonnative preprocessing preserves
the pinned behavior. An unwrapped retained consumer links with no strong imports
and only the existing optional weak getentropy probe. Nine provider controls
remove all archive copies of initialization, debugger, code-index, fun, index,
interpreter data, hash, rwmutex or mutex members before requiring the expected
link rejection.

The focused rolling guest passes 26 fixtures and three controls, including all
fifteen new cases. A fresh unfiltered SMP=2 guest passes all 270 fixtures and
three controls with the same frozen export. All launches use ASID 18, with 269
preceding kernel retirement records carrying root generations 1–269 and the
unchanged nonzero principal. All records report `acknowledged=false forced=false`
for these already exited/aborted fixture domains; this is not cooperative OTP
shutdown qualification.

Read-only disk inspection verifies all 294 persisted payloads, disjoint
allocations and the exact reachable bitmap, leaving 8252 free 512-byte blocks.
Every staged image matches its complete signed hash at its expected cache ID.
The successful code-foundation case releases 1217 C/runtime blocks with zero
remaining, a requested heap peak of 1849100 bytes and a 1168-byte sampled stack.
These are containing-runtime observations, not ERTS suballocator or worst-case
stack proofs. Four serial observer tests and seven rolling observer tests pass.
The manifest verifies 220 input hashes and 105 evidence hashes.

The full campaign uses successive signed generations of `c-runtime-campaign`,
with the existing receipt-owned agent retirement and immutable digest-keyed cache.
Each successor requires the preceding exact-root/principal kernel completion
observation. These are controlled-fixture observations; the real owner independently
enforces retirement before launch. The final owner stays with the agent until
guest shutdown. This qualifies a sequential workload, not 270 concurrently desired
owners; normal principal-scoped adaptive heap history is shared.

The existing 96 MiB disk, 256 deployment slots, ordinary/total CQ policy,
5000 ms clock sample age, 180-second boot and original 60-second transition-plus-
fixture deadlines remain unchanged. No kernel, service, Rust ownership,
resource-policy, persistent-format or ABI implementation changes are included.

The [guest result](../../plans/evidence/erts-code-foundation/guest-result.json),
[configure result](../../plans/evidence/erts-code-foundation/configure-result.json),
[disk inspection](../../plans/evidence/erts-code-foundation/disk-inspection.json) and
[reproduction](../../plans/evidence/erts-code-foundation/reproduction.json) retain
artifact identities and diagnostics.

Success emits INFO `erts.startup.code`; independent capture and file/network sinks
remain open. The [contract](../../reference/erts-code-foundation.md) and
[acceptance](../../plans/erlang-m5-code-foundation.md) retain scope. Atom construction
is next and retains general binary-factory cleanup dependencies through node/process
paths. Atom/export/record/module/registration tables, message pools, code loading,
active permissions/barriers, fun objects, interpreter/BEAM execution, managed
scheduling and orderly OTP shutdown remain open.
