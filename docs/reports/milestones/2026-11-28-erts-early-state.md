# Common ERTS early runtime state

Observed 2026-11-28 on `feature/erlang-runtime`, based on `d75c52a3` plus the
inputs in the [manifest](../../plans/evidence/erts-early-state/summary.json).

The native profile builds actual common term, thread-progress and process
objects and executes their early initialization. Native mutable initializers
prepare their TSD key before changing common state and commit once on startup.
This qualifies the early metadata prefix; full allocator, scheduler,
thread-progress and emulator startup remain open.

The complete repeat passes **69 fixtures and three controls** in one fresh
guest using the explicit reviewed 128-slot deployment campaign profile. All
eight new cases pass, and the success domain reports
`released_blocks=0 remaining_blocks=0` after exact join. The
[guest result](../../plans/evidence/erts-early-state/guest-result.json),
[serial capture](../../plans/evidence/erts-early-state/serial.txt) and
[profile source](../../plans/evidence/erts-early-state/resource-policy.rs)
retain the selected scope and observations. The failed default-profile run
remains separate below. There is no case filtering or deadline extension.

Read-only [disk inspection](../../plans/evidence/erts-early-state/disk-inspection.json)
verifies all 96 payload hashes, disjoint live allocations and the exact persisted
bitmap on the unchanged 16 MiB store, leaving 732 free blocks. This is not an
interruption/recovery qualification.

## Reproduce

Use OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Output directories must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal --native-early-state \
  --clock-sample-age-ms 5000 --otp-source /path/to/otp29 \
  --picolibc-source /path/to/picolibc --output /fresh/early-state
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/early-state --smp 2 \
  --resource-policy "$PWD/crates/catten/src/resource_policy/deployment_campaign.rs" \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output /fresh/early-state-guest
```

Generated upstream Make builds real `erl_term.o`, `erl_thr_progress.o` and
`erl_process.o`; a second compilation uses strict metadata-preflight flags.
The retained consumer links actual `erts_term_init`,
`erts_thr_progress_pre_init`, `erts_pre_init_process`, `erts_thr_progress_data`
and `erts_get_scheduler_data`. Five omission controls reject missing term,
progress, process, common thread-fatal and native TSD code. ELF checks accept no
unresolved strong import; the SDK's optional weak `getentropy` probe retains its
previous qualification. See the
[configure result](../../plans/evidence/erts-early-state/configure-result.json),
[early-state result](../../plans/evidence/erts-early-state/early-state-result.json)
and [link commands](../../plans/evidence/erts-early-state/link-commands.json).

`erl_term.c` remains byte-identical to the pin. Its actual initializer retains
the target's reference/tag representation checks, including compile-time
assertions in the optimized profile. Native-macro removal preserves nonnative
progress/process source and literal whitespace. Function/data sections discard
unused module code; this establishes the selected prefix's linkage, not a
complete dependency closure for all three modules.

## Preparation, publication and observations

The fixture calls term initialization, real common thread early initialization,
thread-progress pre-init and process pre-init in order. It does not invoke the
whole `early_init` routine or skip forward to allocator/scheduler creation.

Each native mutable initializer rejects a worker before reading startup-owned
state and rejects a repeated startup invocation before replacement. Its sole
fallible operation prepares a TSD registration into a local value. Successful
preparation precedes shared-state writes; the remaining common writes are
infallible and end in a commit flag. Progress pre-init publishes the captured
key, NULL internal-state pointer and original initial progress value.
Process pre-init publishes its captured scheduler-data key and original
auxiliary-work descriptions. The fixed native key registry exposes no callback
into these initializers; asynchronous reentrancy remains outside the profile.

The success domain checks distinct committed keys, default NULL thread-progress
and scheduler data, and the actual current/later comparison APIs on startup and
an ERTS worker. Values come from the real API; the fixture does not mutate the
global counter or install synthetic managed participants. The initial value
stays unchanged, and its future value remains unreached. Startup retains its
stack argument through exact join, then shuts down the fixture thread table and
clears thread-event state. Common state remains readable and no C heap block
remains.

These are runtime-lifetime metadata registrations in the existing native TSD
registry. Test-only wrapping borrows their identities while delegating actual
creation to the native backend; it never adopts or deletes the keys. Zero C
heap blocks does not mean the TSD registrations were retired, a grace period
elapsed or physical backing was released. No capability owner, cleanup family
or runtime ABI is added. See the
[current contract](../../../ports/erts/README.md#common-early-runtime-state)
and existing C18 row.

## Rejection coverage and limits

The first complete attempt used the default 64-slot deployment registry and
passed 64 fixtures, including all eight new cases. It then timed out waiting
for launch of `c-erts-console-regular`, the 65th distinct desired deployment.
The [failed result](../../plans/evidence/erts-early-state/failed-default64/guest-result.json),
[serial capture](../../plans/evidence/erts-early-state/failed-default64/serial.txt),
[debugger capture](../../plans/evidence/erts-early-state/failed-default64/lldb.txt)
and [source/identity summary](../../plans/evidence/erts-early-state/failed-default64/summary.json)
remain separate. All 96 stored payloads and the exact bitmap verify, with 734
free blocks on the 16 MiB disk; the
[inspection](../../plans/evidence/erts-early-state/failed-default64/disk-inspection.json)
rules out exhausted disk space for this capture.

The original serial log reports generic launch rejection. Source and trace
establish the registry capacity gate: every successful scoped launch publishes
one record, all 64 distinct deployments remain desired, and no owner is retired.
C exit/abort alone cannot release a deployment record. The next reservation
therefore rejects before domain construction; the agent keeps its bounded
launch backoff. This is separate from the earlier object-store extent defect.

The fixed capacity now comes from trusted `local.deployed_domains`, with the
same default of 64 and a checked range of 1--1024. The explicit reviewed
`deployment-campaign-128` profile selects 128 and inherits every other default.
The runner records the exact profile hash and passes it through the existing
kernel build selector. On the AArch64 layout, the fixed table costs
`400 * slots + 16` static bytes: 25616 at 64 and 51216 at 128, an additional
25600 bytes in the 512 MiB guest. Root/backing limits, ordinary/trusted reserves,
the store-image cache, disk size and observation deadlines keep their existing
settings. No eviction, premature cleanup or new ownership path is introduced.
This does not prove every 128-domain workload fits RAM or qualify arbitrary
registry-lock hold times. The default-profile failure is not relabeled passing.

The [host validation](../../plans/evidence/erts-early-state/capacity-validation.json)
records policy selector/default/custom-profile checks, invalid capacity/path
rejections and seven registry tests. The actual registry's pending/published
boundary controls exercise both 64 and 128 slots; allocation-free cycles,
duplicate/serial fencing, abandonment and concurrent admission remain covered.

Seven separate domains reject repeated progress/process initialization, worker
progress/process calls, each key-preparation failure and failed diagnostic
output. Fault injection returns `EAGAIN` at the fixture link boundary for the
selected native key creation; it is not a saturated-registry experiment. The
observer checks exact preparation counts and prior key/state preservation
before delegating to real abort. A progress preparation rejection publishes no
progress key or process preparation. A process preparation rejection retains
the already-committed progress prefix. Repeated/worker calls admit no replacement
key. Failed output still produces one observed report attempt and terminates.

The worker cases retain their accepted native worker and main argument through
the creation/join path until domain abort. The runner also observes the kernel's
whole-domain abort message. No finalizer, replay or failing-stack cleanup is
accepted. The console keeps its existing serialized, nonreentrant contract;
arbitrary outer lock/IRQ/signal contexts remain unqualified.

This step does not run full `erts_thr_progress_init`, managed/unmanaged
registration, grace periods, deferred reclamation, process/scheduler creation,
allocator initialization or carriers. Global literals, atom publication,
normal emulator shutdown, complete startup and refresh ownership remain M5
work. Initial current/later comparisons grant no reclamation authority and no
physical root-retirement, interruption-recovery or restart qualification.

| Artifact | SHA-256 |
| --- | --- |
| Common early-state archive | `5cde55bd520dfc1360a31145306d752d361c4978658a3f9edbc0151ab7a1ce8b` |
| Selected resource policy source | `3e5ae48ac72a105bfbdde34f92910c7ada8004c7b49c576cb5ee604bf7aad735` |
| Guest kernel | `28227aa09107f5d457aa4052e6f1a65bc056f9dfd6abf1e732d5b3f0740850ba` |
| Guest boot image | `81a8b8ea9a4f67f6e530fc8202314be304ab19f975dcaf9576b6d6e16a08aa3f` |
| Final data disk | `775066c92f7104ed104d77303cb809d8d271864f82832fc80fa6bb1be7a60933` |

The manifest retains source/evidence hashes; the guest result retains signed
image, firmware and QEMU identities. The campaign baseline runs the required
signed AArch64 service build. Python compilation, mode/path rejections, host
policy/registry tests and workspace formatting pass. Binaries/disks remain
unversioned; relevant diagnostics, metadata and payload identities are retained
in the linked evidence.
