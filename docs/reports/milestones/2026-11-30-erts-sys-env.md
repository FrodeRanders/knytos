# Launch configuration, envp and native ERTS environment

2026-11-30, based on `6bd6524ec821f129afab65cf1c56db1f7a61090a` plus the source
and artifact identities in the
[manifest](../../plans/evidence/erts-sys-env/summary.json).

The existing application configuration mechanism now supplies C `envp` and
`environ` before constructors, and native ERTS imports that configuration into
the actual common environment tree. The four-register `_start` contract and
runtime ABI version remain unchanged. This qualifies `erl_sys_args` and native
byte-environment operations; full ERTS VM boot and BEAM execution remain open.

## Signed configuration and C lifetime

`cluster-sign deployment-sign` accepts repeatable `--env=KEY=VALUE` options.
The signed `CDEPLOY6` header uses its previous reserved bytes 42–43 for the
environment length; the versioned `KENV0001` blob follows the capability grants.
Signature verification and release identity cover the complete blob. Duplicate
keys, empty keys, embedded NULs, unknown versions, truncated entries and trailing
bytes reject. The current initial environment shares the launch manifest's
1024-byte data bound. Empty values and additional `=` characters in values work.

The supervisor checks combined manifest count and data storage before creating
the domain, then publishes one zero-flag `Bytes` record keyed `env`. The
encrypted operational connector path uses the same signed record beside its
existing separately owned operational profile. Both retain their existing
launch transactions, captured authority and source borrows. Environment data
delegates no capability and supplies no trusted resource classification.

The CRT uses the strict manifest byte accessor, which distinguishes absence
from invalid matching records. Complete decoding precedes allocation and
publication. One CRT-owned aligned allocation holds the null-terminated pointer
array and copied `KEY=VALUE` strings. Empty environments allocate nothing.
The block remains alive through constructors, main, exact worker joins and
finalizers, then follows ordinary C heap release. Startup rejection occurs
before constructors. Abort retains accepted owners through domain termination.

Checked C entry accessors borrow the original immutable launch page. The guest
constructor reads `LAUNCH_GREETING=native-λ` and an empty value using `getenv`.
Main receives the third `envp` argument and changes the writable C greeting to
`Native-λ`; original configuration access and ERTS import still see `native-λ`.
A finalizer confirms the C copy remains live. ERTS replacement also leaves the
original host-environment lookup unchanged.

## Actual common environment and failure owners

The native build compiles complete `sys/common/erl_osenv.c` and
`erts_sys_env.c` under strict warnings, with an unwrapped consumer and separate
missing-common/missing-adapter link controls. The nonnative common source is
preserved under preprocessing. No unresolved strong provider is accepted.

`erl_sys_args` validates bounded borrowed argv without modifying it, requires
qualified late startup and initializes the real native rwmutex and common tree.
Readiness publishes only after every launch entry has been copied. Host getenv
reads the immutable configuration even before ERTS allocator bootstrap.

Each common native tree admits at most 128 entries, 256 bytes per key,
4096 bytes per value and 65536 key/value payload bytes. Environment nodes use
the actual `ERTS_ALC_T_ENVIRONMENT` mapping to the SYSTEM allocator. Replacement
prepares a complete fallible node before changing the old tree or accounting.
Allocation/admission rejection preserves the old value. Clear recovers the
measured C ABI requested bytes. Identity merge is a no-op; traversal follows
the upstream unordered foreach contract.

| Fixture | Observed boundary |
| --- | --- |
| 241 | Constructor/envp/original configuration separation; real common operations, replacement rejection, bounds, merge/clear, two concurrent workers, exact joins and finalizer lifetime |
| 242 | Repeated args preparation rejects, preserving the ready graph |
| 243 | Worker constructor rejects with its borrowed TSE/callback context retained; exact ASID abort observed |
| 244 | Rwmutex preparation failure retains phase one without readiness |
| 245 | Invalid argc rejects before mutation |
| 246 | Missing late-startup prerequisite rejects before mutation |
| 247 | Second merge preparation fails after one accepted entry; original destination, accepted prefix and complete source remain retained |
| 248 | Second launch import fails; the first copied entry remains owned in phase one and readiness stays false |

Local tree callers retain exclusive ownership. Global operations borrow the
tree under its actual read/write lock. Initial import and merge failure are
terminal; no partial destruction, replay or finalizers occur. Success logs use
INFO `erts.startup.environment`, and CRT environment startup failures use ERROR
`c.runtime`. Independent capture, per-source files and network sinks remain in
the [logging plan](../../plans/userspace-logging.md).

## Initial failures and passing repeats

The prototype linked a second `erts_sys_explicit_host_getenv` beside the old
bootstrap provider. Strict compilation passed, but the real consumer failed
with a duplicate symbol. The
[failed link](../../plans/evidence/erts-sys-env/failed-duplicate-consumer.txt),
[original adapter](../../plans/evidence/erts-sys-env/failed-duplicate-adapter.c),
[bootstrap](../../plans/evidence/erts-sys-env/failed-duplicate-bootstrap.c) and
[archive identities](../../plans/evidence/erts-sys-env/failed-duplicate-identities.json)
are retained. The existing provider now implements immutable launch lookup;
the native adapter supplies no duplicate.

The first focused guest reached the real configured constructor, envp and
import, then failed a fixture assertion that incorrectly required sorted
iteration. Upstream `env_rbt_foreach` is explicitly unordered. The
[original fixture](../../plans/evidence/erts-sys-env/failed-order-fixture.c),
[serial](../../plans/evidence/erts-sys-env/failed-order-serial.txt),
[result](../../plans/evidence/erts-sys-env/failed-order-result.json) and
[executed identities](../../plans/evidence/erts-sys-env/failed-order-identities.json)
remain separate. The corrected fixture checks exact membership and allows
either traversal order in partial merge retention. A fresh immutable export
passes the focused run. The original missing-success timeout remains recorded;
the 60-second observation deadline was not extended.

The first unfiltered campaign passed 169 fixtures, including all eight new
environment cases, then repeatedly failed to launch `c-erts-console-regular`.
The [original result](../../plans/evidence/erts-sys-env/failed-campaign-result.json),
[serial](../../plans/evidence/erts-sys-env/failed-campaign-serial.txt),
[snapshot](../../plans/evidence/erts-sys-env/failed-campaign-lldb.log) and
[identities](../../plans/evidence/erts-sys-env/failed-campaign-identities.json)
are retained. Its disk independently verifies all 201 stored payloads and the
exact bitmap, with 32506 free blocks. A diagnostic replay used the exact same
signed fixture images and original policy, while adding a launch-rejection log.
It reached the same boundary and reported
`Load(CompletionQueue(ResourceLimit))`. The
[replay result](../../plans/evidence/erts-sys-env/diagnostic-campaign-result.json),
[serial](../../plans/evidence/erts-sys-env/diagnostic-campaign-serial.txt),
[runner](../../plans/evidence/erts-sys-env/diagnostic-campaign-runner.py) and
[identities](../../plans/evidence/erts-sys-env/diagnostic-campaign-identities.json)
identify this as a diagnostic image-reuse run, separate from fresh qualification.

The opt-in campaign had raised deployment slots to 256 while retaining the
default 1536 ordinary queue ceiling. Each loader domain owns nine CQs;
256 retained domains alone require 2304. The campaign now admits 3072 ordinary
queues/6 MiB backing within 4096 total queues/8 MiB, retaining trusted headroom.
Per-domain limits, defaults, captured sponsorship and retirement rules stay
unchanged. The real policy/counter harness checks cohort admission, ordinary
rejection, trusted reserve and refund. Launch failures now report their existing
typed error instead of erasing it from the console diagnostic. The failed run
and replay retain their original 60-second observation deadlines.

The first host invocation rejected two local loopback tests under sandbox
restrictions. A subsequent invocation outside the repository selected an older
default nightly and failed on allocator feature support. The
[sandbox failure](../../plans/evidence/erts-sys-env/host-sandbox-failure.txt) and
[toolchain failure](../../plans/evidence/erts-sys-env/host-toolchain-failure.txt)
remain separate from the successful suite with explicit
`nightly-2026-11-14` and local socket access.

## Validation and remaining gates

The fresh unfiltered M5 campaign passes **174 signed fixtures and three
controls** in one guest. The focused environment run passes 19 fixtures and
three controls. The final disk inspection verifies all **201 persisted
payloads**, their hashes, disjoint allocations and the exact reachable bitmap,
leaving **32504 free 512-byte blocks**. The regular environment fixture releases
170 CRT heap blocks with zero remaining, peak requested bytes 742819 and sampled
stack use 5328 bytes. These are logical C heap and sampled-stack observations.

The complete worker-libc campaign passes **32 fixtures and three controls**.
The pinned host suites pass **533 tests across 31 suites**, with four serial
observation tests, three signer rejection controls and three resource-policy
harness tests also passing. The signer controls reject duplicate names, empty
names and oversized initial records before creating an output file.

Both AArch64 SMP=2 kernel boots complete all **17 registered deferred tests**:
one under defaults and one under the changed campaign policy. Their real CQ
pressure checks cover independent count/byte exhaustion, partial loader
rollback, trusted reserve, total exhaustion and exact recovery. Build-script
outputs preserve the selected policy paths alongside the kernel identities.

Validation results are recorded in the
[summary](../../plans/evidence/erts-sys-env/summary.json),
[full guest result](../../plans/evidence/erts-sys-env/guest-result.json),
[focused result](../../plans/evidence/erts-sys-env/focused-result.json),
[worker-libc result](../../plans/evidence/erts-sys-env/worker-libc-result.json),
[host suites](../../plans/evidence/erts-sys-env/host-suites.json) and
[default kernel serial](../../plans/evidence/erts-sys-env/kernel-serial.txt).
The [campaign kernel serial](../../plans/evidence/erts-sys-env/kernel-campaign-serial.txt),
[policy harness](../../plans/evidence/erts-sys-env/resource-policy-host-tests.txt) and
[signer controls](../../plans/evidence/erts-sys-env/cli-controls.json) retain the
additional capacity and input-rejection checks.

The [reproduction commands](../../plans/evidence/erts-sys-env/reproduction.json)
use the same frozen native export for focused and unfiltered M5 execution.
Build manifests identify presigning ELFs; executed signed ELF hashes are
recorded separately. Final formatting removes exactly one extra trailing LF
from the native adapter; the manifest retains both source hashes and the
qualified source. The 64 MiB campaign disk was selected before launch from
the previous exact free-space inspection, retaining the existing 256-slot
campaign policy. Default disk size, default deployment slots and the object
store extent format remain unchanged. Clock sample age stays 5000 ms, boot
deadline 180 seconds and case observation deadline 60 seconds.

This qualification is AArch64 QEMU SMP=2. It supplies no physical retirement,
managed grace-period or coordinated halt proof. The
[application environment contract](../../reference/application-environment.md),
[current M5 step](../../plans/erlang-m5-sys-env.md) and existing C18 owner-family
row record its scope. Remaining gates include term/filename conversions,
`erl_sys_init` and platform floating-point/finalization hooks, real managed
participants and scheduler records, initialized time supervision/refresh,
managed driver dispatch, whole emulator link/boot, authenticated BEAM modules
and coordinated shutdown.
