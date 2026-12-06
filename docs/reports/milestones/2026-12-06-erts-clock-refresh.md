# Native service UTC refresh and init completion — 2026-12-06

Native services now refresh their authorized UTC sample through the existing
startup/poller, retaining the qualified five-second sample-age limit. Refresh
queries run outside ERTS locks and managed thread-progress participation.
A longer boot also exposed and corrected a startup-observer race: script
progress `started` is distinct from init's normal boot-worker completion.
The final two-normal campaign passes 12 fixtures and three controls; the default
single-normal focused campaign also passes. M5 remains open.

## Reactor policy and retained ownership

The service-only [adapter](../../../ports/erts/erts_clock_reactor.c) publishes
a fresh sample before schedulers start. The
[poll patch](../../../ports/erts/otp-29.1.2-clock-reactor.patch) then refreshes at
the lock-free check-I/O entry, bracketing the entire potentially blocking query
with thread-progress `prepare_wait`/`finalize_wait`. ERTS clock getters still use
only local projection. No native participant is added, and signed thread/stack,
heap and artifact limits remain unchanged.

The immutable qualified export supplies a 5000-ms age limit; service mode
requires at least 4000 ms to accommodate the existing one-second C query budget.
Refresh interval is age/4, currently 1250 ms. Native poll waits cap their
remaining interval at the next absolute policy deadline. A policy wake does not
expire an unrelated original ERTS poll deadline or restart its budget; source
readiness is checked again through existing owners after query activity on the
same CQ.

The Rust query adapter retains its actual connection, pending call, reply,
mapping and cleanup ownership. The C policy retains only a copied non-owning
sample. Busy local publication admits at most four attempts, spaced by
interval/4, retaining that exact sample and counter anchor. Reader-pin release
has no notification API; this is explicitly bounded policy backoff, not a
readiness wait. No query is replayed. Query busy/errors, publication expiry,
exhausted admission, scalar-clock/log failure and overflow are terminal and
fence the adapter through domain abort. Getters continue to reject stale data;
no UTC, age, uncertainty or drift field is rewritten to conceal expiry.

Structured `erts.time` records identify completed publication sequences and
attempt counts. They acknowledge local log copying, not clock accuracy or
remote delivery. The synchronous query may occupy the poller for its existing
one-second budget; asynchronous integration and timer-latency/pressure
qualification remain open.

## Boot completion race

OTP `notify_when_started` accepts either internal started status or script
progress `started`. The longer workload produced a terminal observer error
`{badmatch,{starting,started}}` after completing its reads. The earlier adapter
incorrectly assumed the progress notification also implied boot-worker exit.

The service-only init adaptation now prepares a unique episode reference and
sends its observer `{native_init_complete,Init,Token,BootPid}` from the exact
`{'EXIT',BootPid,normal}` branch. The observer retains its original watchdog,
monitor and deadline through that event, then requests status from init's
updated receive loop. It does not poll, accept arbitrary progress as completion,
restart boot or acknowledge native cleanup. The manifest requires
`init_completion_notification: true`; results retain the boot-worker PID.

The episode-token path also reached a retained pseudo-process-era dictionary
GC rejection during initial managed `put`. A service-only patch now allows the
three upstream dictionary GC paths only for internal managed PIDs; empty pseudo
processes and nonexperimental builds keep terminal rejection. The workload checks
300 added values across growth, explicit GC, enumeration and erase-all, then
restores its original dictionary. This qualifies bounded successful managed
relocation, not allocation/GC failure recovery or pseudo-process GC.

## Qualification and preserved failures

The final workload keeps the application idle for 6500 ms, then four monitored
workers perform 12000 UTC reads in 100 batches with 60-ms receive timers and
explicit GC. The original workload budget remains **20000 ms**, with an
independent 30000-ms boot watchdog selected before the first native run.
UTC is only required to be available and positive, not monotonic.
Both stock OTP scheduler references pass. Native full/focused results and
publication counts are recorded in the accompanying evidence validation.

The native verifier requires sequential publications across idle/active phases,
the unchanged 5000-ms age policy, observed duration beyond 12.5 seconds, four
exact worker/native-cleanup correlations, normal LP placement and init's exact
normal boot-worker completion with preceding native local cleanup. It rejects
12 corrupted captures in the two-normal profile and eleven in the default profile.
Ten policy cases pass under host UBSan, including query-side busy being terminal
while local publication busy retains the prepared sample. These status controls
do not qualify native IPC mapping-failure or uncertain cleanup paths.

Four earlier dispositions remain separate:

- An unexecuted build failed because an edited patch command had extra file
  arguments. Its source, command ledger and diagnostic are retained.
- The first native workload used one two-millisecond timer per read. UTC
  publication continued for 16 sequences, but the worker phase missed the
  original 20-second budget and aborted. The capture also shows removal of the
  default logger handler during failure reporting. The final fixture batches
  the same reads between fewer timer waits, preserving both original budgets.
  This successful composition does not explain the earlier timing failure or
  qualify two-millisecond timer latency or failure-report formatting.
- The batched workload completed but the old observer aborted on
  `{starting,started}`. That capture motivated the exact completion event above;
  it remains a failed campaign, with no successor claim.

- The first exact-completion build aborted before init registration on
  `collect native process dictionary`. Its capture remains separate; the
  managed-only dictionary GC patch and value checks address that boundary.

The final two-normal campaign passes all 12 fixtures and three controls. Its
workload spans 13.056239 seconds from first publication to workload readiness,
with 11 publications and a maximum observed log gap of 1.268276 seconds. All
12 verifier controls reject. These finite observations are not a worst-case
latency guarantee. The signed replacement remains forced and unacknowledged,
with the exact retirement receipt before the successful C successor.

The default profile spans 13.043343 seconds with 11 publications and a maximum
observed gap of 1.263287 seconds; all eleven verifier controls reject.

| Unsigned deployment artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Final two-normal service | 3,899,696 | `8f0e0630cb3ad2402b5066181a3d25cb89a1227c3bcb0ca3f0201daf7ca24711` |
| Final default service | 3,899,680 | `50d2d55864d7d45a0f3ca1d4421e27eeee9d9c96234d4273d95a0baa2873df55` |
| Earlier timer-deadline failure | 3,899,696 | `35a3c5f81407cf0e78316753d87afe8ecbe81cc055733c452f5a5934336cc950` |
| Earlier init-status failure | 3,899,696 | `62dab76d8bace1bbadc000729b2f1a9236059a9774aa24f5a370680346490d18` |
| Earlier dictionary-GC rejection | 3,899,696 | `1751341cf59fa9b7da4750006cd5d2b54a3b0bf6d44f5e596d1b3eb7bd85187f` |

## Reproduction and evidence

Compile `ports/erts/tests/clock_refresh_service.erl` with the usual deterministic
native flags, copy its `.app`, then build service mode with
`--boot-timeout-ms 30000`. Add `--normal-schedulers 2` for the two-normal profile.
Run the normal service campaign with exact record
`clock_refresh_service ready workers=4 reads=12000 idle_ms=6500 schedulers=2`
(or `schedulers=1`), then run `ports/erts/tests/check-clock-refresh-service.py`
against its result and build manifest. Use `--erts-boot-probe-only` for focused
qualification and fresh output directories. Run
`ports/erts/tests/check-clock-reactor.py --output NEW_DIRECTORY` for host policy
checks. The input/evidence manifests retain the exact compilation commands.

The [evidence directory](../../plans/evidence/erts-clock-refresh/) retains final
and failed build/run manifests, serial captures, checker results, host inputs
and policy checks, 1,565 verified repository source references and a SHA-256
ledger. Earlier captures and
source snapshots remain independently identifiable. No Rust, native ABI or
resource-policy source changed. OTP remains pinned to
`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`; native campaigns use QEMU 11.1.3,
two Cortex-A710 vCPUs, 512 MiB RAM, a 64-MiB development disk, `time=call` and
`erts_kernel.rs`. The manual was rebuilt and affected pages visually reviewed.

Full `erl_start`, orderly native shutdown, correction accuracy and sustained
pressure remain open. The earlier startup-rollback signal-queue incident remains
unresolved; these runs do not establish its cause. Hardware-derived initial
sizing is optional follow-up and connection transfer remains deferred.
