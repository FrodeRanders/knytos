# Official BEAM on two normal schedulers — 2026-12-06

Service builds now accept `--normal-schedulers 2`. The opt-in profile runs
ordinary Erlang processes on two actual normal ERTS schedulers, with native
threads pinned to LP1 and LP0. One normal scheduler remains the default.
The final signed two-vCPU campaign passes **12 fixtures and three controls**;
an independent checker verifies exact normal-scheduler/LP observations and
cross-scheduler message results. M5 remains in progress.

## Coherent fixed profile

The [experimental patch](../../../ports/erts/otp-29.1.2-two-schedulers.patch)
selects two schedulers throughout the actual constructor path: canonical
`-S2:2`, global allocator guards, scheduling/run-queue initialization, five
managed thread-progress participants, two reader/counter groups, three counter
slots, and code-lifecycle initialization. Dirty CPU/I/O counts stay one each.
Existing phase/identity guards and shared allocator locking remain enforced.
No topology, VM table or interpreter implementation is substituted.

The [ethread adapter](../../../ports/erts/ethr_thread.c) shares its existing
creation body between the default LP1 entry and a private experimental
explicit-LP entry. The normal scheduler constructor selects LP1 then LP0.
The existing roster retains the callback, arguments, prepared context, exact
native thread and original lifetime obligations. Invalid processor and missing
entry controls reject without changing the caller's thread identity. Accepted
threads stay owned through exact join or domain retirement. No raw capability,
alternate native owner, new queue or detached reaper is introduced.

The builder links this adapter override only for the two-scheduler selection;
the captured SDK stays immutable. Other native workers remain on LP1 and
startup retains CQ zero. Common CPU topology remains the explicit unbound
fallback; this does not qualify general hardware discovery or ERTS CPU binding.

The seven participants are two normal schedulers, dirty CPU, dirty I/O,
auxiliary worker, system-message dispatcher and startup/poller. Capacity remains
eight, including startup, with the original private CQ/TSD/errno/event backing
and one-byte synchronization waiter bitmap. The signed deployment still admits
eight threads with 64 stack pages each. No capacity, heap, artifact or backing
ceiling is enlarged.

Scheduler count, deployment admission and runtime capacity are separate knobs.
The current build option accepts 1 or 2, with 2 restricted to service builds.
The signed thread limit can restrict admission. Raising it does not enlarge
the compile-time roster, queues, participant storage or bitmap. Increasing that
capacity requires coordinated changes and qualification. Erlang process count
is independent of native thread count.

## Workload and authoritative observations

The [SMP application](../../../ports/erts/tests/smp_service.erl) starts two
linked processes with explicit normal scheduler selections. They exchange
1,000 map/binary requests and 1,000 replies, verify sequence/payload equality
and independent checksums of 500500, and explicitly collect each lane's heap.
One original two-second deadline covers the exchange and its waits; it is not
extended after wakes. Both lanes then remain live under the application.

A test-only `system_info(knytos_scheduler_marker)` branch executes in normal
scheduler context. It checks the actual current scheduler against the process
scheduler and emits its actual number through synchronous native logging.
The kernel adds the LP/ASID. Final observations from ASID 28 include:

```text
[EL0 LOG] lp=1 asid=28 [log level=INFO id=erts.smp] normal_scheduler=1
[EL0 LOG] lp=0 asid=28 [log level=INFO id=erts.smp] normal_scheduler=2
smp_service ready schedulers=2 messages=2000 checksum=1001000
{knytos_beam_service,smp_service,started}
```

Timestamp prefixes are omitted above. The
[checker](../../../ports/erts/tests/check-two-schedulers.py) requires exactly
one of each normal marker and both lane result records for the launched ASID.
It rejects both markers on LP1, missing/duplicate markers and an altered
checksum. Logical scheduler numbers alone are insufficient LP evidence.
This verifies execution on both guest logical processors, not a throughput or
scaling measurement. Unbound balancing and sustained allocator/GC pressure
remain unqualified.

The existing signed replacement control requires the exact ASID 28/root
generation 1/principal `0xa4497f1c63450bbf` receipt with
`acknowledged=false forced=true` before descriptor generation 2 launches the
C successor. That successor and the independent C survivor pass. VM/native
state stays retained for service lifetime; GC and markers supply no native join
or physical-release authority. Cooperative shutdown remains open.

## Earlier attempts and regression scope

The first build failed before linking because the experimental header included
standalone ethread types in a translation unit that already had OTP's types:
`typedef redefinition with different types` for `ethr_thr_opts` and
`ethr_init_data`. The extension header now uses the caller's existing interface.
Failed-build commands and relevant original diagnostics are retained separately;
no ELF or complete final build ledger was produced by that attempt.

The first focused guest run completed the two-scheduler workload and signed
replacement, but its lane log records both appeared on LP1. Those records used
`display_string/2`, which pinned OTP declares in `erl_dirty_bif.tab` as
`dirty-cpu erlang:display_string/2`. They observed the dirty CPU scheduler,
not normal-scheduler placement. That run remains a passing workload/retirement
observation without normal-LP qualification. The added normal-context marker
closes the observation gap in the final campaign; it does not change placement.

The default one-scheduler service passes its focused signed campaign and all
79 exact native logger records from the preceding logger workload. Its native
core archive matches the preceding checkpoint; the rebuilt executable has a
different identity and was requalified. The separate current-source worker-libc
case-43 campaign passes 12 fixtures and three controls. It fills seven worker
slots, checks full-admission rejection and unchanged outputs, exact joins,
TSD destructor identity, stale generation rejection, slot reuse and zero final
C allocations. This qualifies the adapter's retained default path, not native
VM-cohort joins.

## Artifacts and reproduction

OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. Qualification
uses QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, the preselected 64 MiB disk,
`time=call` and the trusted `erts_kernel.rs` resource policy.

| Artifact | SHA-256 |
| --- | --- |
| Final two-scheduler unsigned ELF, 4,087,328 bytes | `31885b17e6e147136909c5750b33b2aa8c41f9a4451fac14fc69db4d302bc2c2` |
| Earlier workload-only ELF | `a4122b940e5b6a48ac36fc7ad09217aaf2da4d11cd0c091ea22adff1453ae322` |
| Default one-scheduler regression ELF | `551ec75f32ee574c12dc5ccea5a291b2ac371f29afbd84978b28ad688427baf6` |

The [evidence directory](../../plans/evidence/erts-two-schedulers/) retains build
commands/manifests, application compilation identities, runner results, serial,
checker results/unsafe controls and source/hash coverage, including earlier
source bytes where needed. The earlier patch is stored as a lossless JSON line
array to preserve its diff-context whitespace; source coverage identifies that
representation and the original decoded hash. Serial text is normalized only from CRLF to LF and
stored losslessly as JSON line arrays, with original/decoded/stored identities.
Complete executables, dependency trees and disks are identified, not committed.

After compiling the test application and copying its resource into `ebin`:

```sh
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --normal-schedulers 2 --application-dir /path/to/ebin \
  --output /tmp/erts-two-schedulers-build
python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-two-schedulers-build/beam-boot.elf \
  --erts-service-record 'smp_service ready schedulers=2 messages=2000 checksum=1001000' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --output /tmp/erts-two-schedulers-run
python3 ports/erts/tests/check-two-schedulers.py \
  /tmp/erts-two-schedulers-run/result.json
```

Three CLI controls reject two schedulers outside service mode, unsupported count
3 and a one-LP campaign before output creation. Python compilation and diff
whitespace checks pass. OTP/Picolibc sources remain clean. No Rust source changed.
The rebuilt manual's changed pages were visually reviewed. The libc README now
distinguishes the default single-thread profile from BEAM's worker/service libc.

Arbitrary scheduler counts, larger native capacity, complete topology/binding,
unbound balancing and sustained SMP failure/GC/allocator pressure remain open,
alongside the existing broader OTP, storage/network and native shutdown gates.
The earlier startup-rollback signal-queue fault remains unresolved.
