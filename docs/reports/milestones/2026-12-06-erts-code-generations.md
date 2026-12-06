# Native OTP code generations and soft purge — 2026-12-06

The existing native BEAM executes bounded OTP code replacement without emulator
changes. Three versions embedded in one signed image exercise two simultaneous
code generations, rejection of a third load, explicit process migration, soft
purge and final unload. The full two-normal-scheduler campaign passes **12
fixtures and three controls**; the default single-normal-scheduler focused
campaign also passes. M5 remains open.

## Workload and observed contract

The [input builder](../../../ports/erts/tests/build-upgrade-input.py) compiles
`upgrade_target.erl` three times with distinct version constants, then embeds
the BEAM binaries in generated `upgrade_versions` code. The normal service
packager validates/captures that generated module and `upgrade_service`; its
native executable signature covers all payload bytes. No unsigned file or
network input is introduced. Synthetic version filenames passed to the code
server are metadata, not files that the guest opens.

The [workload](../../../ports/erts/tests/upgrade_service.erl) runs these checks:

1. Load version 1 with `code:load_binary/3`. Reject malformed bytes through
   `code:atomic_load/1`, preserving current code and absence of old code.
2. Start four monitored workers on the selected normal schedulers. Each remains
   in a local version-1 receive loop with independently checked state.
3. Atomically load version 2. External calls report version 2; all four existing
   workers still report version 1 and unchanged state. An attempted version-3
   atomic load returns `{error,[{upgrade_target,not_purged}]}` without modifying
   either running generation.
4. Soft purge returns false while old code executes. All workers remain alive
   and responsive. Each reports an old-code reference through
   `erlang:check_process_code/2`, then takes an explicit remote tail call to
   current code, preserving state plus one checked increment. After the exact
   migration reply, its old-code check returns false. Soft purge then succeeds
   and `check_old_code` returns false.
5. Load version 3 and repeat coexistence, purge refusal, four migrations and
   successful purge for version 2. All workers exit normally through exact
   monitors. Delete current version 3 and soft-purge it; loaded metadata and
   callable exports disappear.

Literal tuples and 257-byte binary values from every version remain in the
service's dictionary and private ETS table. Complete values are compared after
each old-code purge and explicit GC, and after final unload. The live server
retains that table and its values through subsequent domain retirement.
The purger, literal collector and thread-progress protocol remain the owners of
accepted scans/copies and delayed reclamation. These observations establish
logical code absence and value preservation, not physical literal-area release,
allocator refunds or a VM grace-period receipt.

One original five-second workload deadline spans both transitions and worker
receives; final completion checks that deadline. The independent ten-second
service-boot watchdog remains the terminal bound for synchronous startup calls.
No uncertain operation is replayed: version-3 retry follows its exact rejected
load result and the completed purge of version 1. This tests eight migrations,
two refused soft purges and three successful soft purges, without hard purge or
forced worker death.

## Native and stock reference results

Both stock OTP scheduler profiles pass the same semantics before native runs.
Malformed bytecode deliberately produces an error diagnostic on the host;
its expected returned error and subsequent successful workload remain captured.
There was no failed native campaign in this checkpoint.

Native ready records are:

```text
upgrade_service ready generations=3 workers=4 migrations=8 refused=2 purged=3 schedulers=2
upgrade_service ready generations=3 workers=4 migrations=8 refused=2 purged=3 schedulers=1
```

The [verifier](../../../ports/erts/tests/check-upgrade-service.py) checks artifact
and manifest identities, native/managed init identity, nine ordered transition
records and four distinct worker PIDs, each with exactly one preceding native
process-local cleanup record. The two-scheduler profile also requires normal
scheduler 1 on LP1 and scheduler 2 on LP0. Nine corrupted captures reject missing
cleanup, wrong/duplicate worker identity, missing third-load rejection,
purge-before-migration, missing purge refusal/readiness, wrong init identity and
both normal markers on LP1. The default profile rejects the other eight controls.

The full campaign uses service ASID 28 and the focused campaign ASID 18. Both
kernel retirement receipts bind root generation 1 and principal
`0xa4497f1c63450bbf`, with `acknowledged=false forced=true`, before a successful
generation-2 C successor. The full campaign also checks an independent C survivor.
This remains forced whole-domain replacement, not orderly VM stop or native joins.

| Unsigned deployment artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Two-normal-scheduler upgrade service | 3,907,760 | `5b6956e4a50814b0ccbff91e61ea947cb2d02d5e88469e8f157084f1decbe3c4` |
| Default single-normal-scheduler upgrade service | 3,903,712 | `abbf2e4aa1510e73cfb3ed95cc8ea2513d519ae2b5205101d84f562875e63623` |

## Reproduction, evidence and remaining work

The [reference recipe](../../reference/erts-boot-probe.md#two-code-generations-and-soft-purge)
builds both stock references and native inputs. Run the normal service campaign
with the appropriate ready record, then invoke the verifier against its result
and native build manifest. Add `--erts-boot-probe-only` for focused qualification;
omit `--normal-schedulers 2` and change the record to `schedulers=1` for the default.
Every output directory must be new.

The [evidence directory](../../plans/evidence/erts-code-generations/) retains
input compilation/host logs, all generated input artifacts in a lossless base64
record, complete native build/command manifests, campaign/checker results,
lossless serial JSON line arrays and original/normalized serial identities.
Host text logs normalize CRLF to LF, with both identities retained separately.
Source coverage resolves 1,194 consumed repository references; a SHA-256 ledger covers
all retained evidence files except itself. Diagnostic and deployment ELFs retain
identical PT_LOAD tuples and payload bytes. Python syntax and whitespace checks
pass; the rebuilt manual's affected pages were visually reviewed.

OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. Native campaigns
use QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, a 64-MiB development disk,
`time=call` and the trusted `erts_kernel.rs` policy. No runtime, kernel, native
ABI or admission-policy source changed; the existing interpreter/code machinery
already supports these bounded operations. Eight native slots, signed
eight-thread/64-stack-page limits, 16-MiB heap policy and 4-MiB artifact ceiling
remain unchanged.

This is a prerequisite for future updates to a running VM, not an external
signed-update facility. Transport, per-update signature/authorization and
anti-rollback policy, staged bundle admission, `.appup`/`.relup` orchestration and
rollback remain open. Pending-purge fun calls, hard purge, NIF unload,
allocation/GC failure, concurrent update clients and sustained reclamation
pressure are unqualified. Full `erl_start`, orderly native shutdown and the
earlier startup-rollback signal-queue incident remain open. These passing runs
do not establish that incident's cause. Hardware-derived initial sizing remains
optional follow-up; connection-state transfer remains deferred.
