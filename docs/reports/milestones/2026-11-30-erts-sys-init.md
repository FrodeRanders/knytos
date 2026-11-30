# Native ERTS platform completion and IEEE controls

2026-11-30, based on `81de2add99d862d70f9c1e659977231a970787a5` plus the source
and artifact identities in the
[manifest](../../plans/evidence/erts-sys-init/summary.json).

Native `erl_sys_init` now executes after validated arguments/environment. It
configures the actual locked fixed stdout stream, calls the pinned float
module's native initializer and publishes readiness after FPCR/FPSR readback.
The kernel and runtime ABI are unchanged. Complete common `early_init`, managed
participant publication, full ERTS VM boot and BEAM execution remain open.

## Platform state and containing owners

Startup enters once after system arguments and environment readiness. Phase one
marks entered stream preparation; phase two retains completed stream setup and
any entered float preparation; phase three publishes verified completion.
The float witness separately distinguishes unstarted, entered and verified
preparation. Repeated, worker, missing-prerequisite and out-of-phase float calls
reject before changing FP state. Rejection never replays initialization, runs
finalizers or destroys the earlier allocator/I/O/progress/late/environment graph.

The real Picolibc `setvbuf` locks the existing fixed stdout stream. Its native
callback already delegates line buffering to the Rust console; initialization
adds no C heap allocation. No terminal mode, descriptor or Unix signal interface
is introduced. Startup writes zero FPCR/FPSR and checks the registers, establishing
round-to-nearest, gradual underflow, ordinary NaNs, masked exceptions and clear
status. Failed readback would retain entered preparation through abort.

The existing kernel owns FP/SIMD preservation and fresh-worker state. Native
ERTS sets local controls without reconstructing a kernel owner. The guest
observes two fresh workers, sets opposite rounding modes and separate sticky
status bits, and performs 64 event handshakes with startup. Each worker checks
its actual halfway-addition result and its own registers after waking. Startup
retains zero controls/status. Exact joins precede event destruction and clear.

| Fixture | Observed boundary |
| --- | --- |
| 249 | Dirty startup controls normalize; actual stream setup allocates no C heap bytes; real numeric conversions and precision controls; two workers retain separate FP state across waits and exact joins |
| 250 | Repeated initialization preserves the ready graph and deliberately changed FP state |
| 251 | Worker initialization rejects with its TSE/callback payload retained; exact ASID abort observed |
| 252 | Injected unstarted setvbuf failure retains phase one and unchanged FP state |
| 253 | Injected rejection before the actual float hook retains completed stream setup in phase two and unchanged FP state |
| 254 | Missing system arguments rejects before mutation |
| 255 | Calling the float hook outside system-initialization phase two rejects before mutation |

The injected float rejection occurs before the hardware helper, not after a
partial hardware write. Positive execution supplies the real readback check;
this batch does not inject a hardware write/readback failure. Accepted earlier
heap blocks and requested bytes remain unchanged at each terminal control.
These observations establish no physical retirement, managed grace period,
coordinated halt or arbitrary outer-context cleanup authority.

## Pinned numeric code and native bounds

The native build copies the pinned `sys/unix/sys_float.c` into its platform
directory. Its initializer calls the actual native helper; its parsing and
formatting algorithms remain upstream code. Nonnative preprocessing preserves
the original branch. Native scientific formatting checks precision against
`INT_MAX` and output capacity before narrowing/writing, then supplies the actual
formatter's required `int` precision.

The fixture round-trips positive/negative zero, ordinary values, the least
normal and least subnormal double and the largest finite double. It also
exercises comma fallback, syntax rejection, overflow/underflow, truncation and
impossible precision without changing the sentinel output. Strings and output
buffers remain caller-owned; parsing retains upstream comma-mutation and
error-output semantics. This is component qualification, not arithmetic BIF or
term integration.

The native header supplies upstream value-based error checks: actual nonfinite
results select the error action; finite inexact/subnormal values do not fail
merely because sticky status exists. The exception-context argument is unused
by this policy. It supplies no signal or per-process exception mechanism.

Whole native/float modules and the fixture compile under strict warnings.
An unwrapped retained consumer links the actual providers; omitting either
platform or float provider produces its expected undefined-symbol failure.
Every strong import resolves; the SDK's existing optional weak `getentropy`
probe remains separate.
The [fast-math control](../../plans/evidence/erts-sys-init/fast-math-rejection.json)
also rejects compilation with the exact native IEEE-profile diagnostic; the
native result checks cannot be qualified under that optimization mode.

## Initial compile and prototype

The first preliminary strict float compile exposed a missing
`__ERTS_FP_CHECK_INIT` macro in the native header. The
[source](../../plans/evidence/erts-sys-init/initial-float-source.c),
[header](../../plans/evidence/erts-sys-init/initial-platform-header.h),
[diagnostic](../../plans/evidence/erts-sys-init/initial-float-strict.txt) and
[identities](../../plans/evidence/erts-sys-init/initial-float-identities.json)
remain separate from passing repeats. The native header now implements the
upstream value-based policy, and the final whole-module build passes.

The prototype guest passed 18 fixtures and three controls before the checked
scientific-precision branch. Its
[result](../../plans/evidence/erts-sys-init/prototype-result.json) and
[serial](../../plans/evidence/erts-sys-init/prototype-serial.txt) are retained
separately. The guest fixture added a post-init heap assertion after prototype
configure preflight; the two exact fixture identities and reconstruction of the
preflight version are recorded in
[the fixture record](../../plans/evidence/erts-sys-init/prototype-fixture-identities.json).
Final acceptance uses a fresh immutable export whose source identities match
the final fixture and modules. No deadline or clock policy was extended.

## Validation and remaining gates

The fresh unfiltered campaign passes **181 signed fixtures and three controls**.
All **208 persisted payloads**, their hashes, disjoint allocations and the exact
reachable bitmap verify, leaving **26748 free 512-byte blocks**. The positive
platform fixture releases 170 C heap blocks with zero remaining, peak requested
bytes 675100 and sampled stack use 1168 bytes. System initialization itself
adds zero C heap bytes/blocks. These are logical C heap and sampled-stack
observations, not physical-retirement proofs.

Four serial-observation host tests pass. Strict whole-module/fixture compilation,
two real-provider omission controls and fast-math profile rejection pass. No
Rust or kernel implementation changes are part of this batch; the new guest
checks exercise preservation through the existing kernel's actual waits and
context switches.

The [full guest result](../../plans/evidence/erts-sys-init/guest-result.json),
[configure result](../../plans/evidence/erts-sys-init/configure-result.json),
[disk inspection](../../plans/evidence/erts-sys-init/disk-inspection.json) and
[reproduction commands](../../plans/evidence/erts-sys-init/reproduction.json)
retain acceptance evidence. Build manifests identify presigning ELFs; executed
signed ELF hashes are recorded separately. The complete campaign uses one guest
with the existing explicit 64 MiB disk and reviewed 256-slot campaign policy,
including 3072 ordinary/4096 total CQs with 6/8 MiB backing. Defaults and the
object-store format remain unchanged. Clock sample age stays 5000 ms, boot
deadline 180 seconds and case observation deadline 60 seconds.

Success uses checked INFO `erts.startup.platform`; all records still flow
through the console. Independent capture, per-source files and network sinks
remain in the [logging plan](../../plans/userspace-logging.md).

This qualification is AArch64 QEMU SMP=2. The
[platform contract](../../reference/erts-platform-startup.md),
[current M5 step](../../plans/erlang-m5-sys-init.md) and existing C18 row record
its scope. Remaining gates include complete common early startup, actual
managed participants and scheduler records, initialized time supervision and
refresh, managed driver dispatch, whole emulator link/boot, authenticated BEAM
modules and coordinated runtime shutdown.
