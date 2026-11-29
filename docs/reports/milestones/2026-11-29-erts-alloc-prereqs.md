# Native ERTS allocator prerequisites

Qualified 2026-11-29 on `feature/erlang-runtime`, based on `58100fff` plus
the inputs in the [manifest](../../plans/evidence/erts-alloc-prereqs/summary.json).

Actual ordinary best-fit, address-ordered best-fit and good-fit now execute
local allocation, resize, free, worker handoff and stop on native system backing.
The actual common timer-type size query executes before timer initialization.
Four whole common modules supply six additional global-init dependencies; the
retained global initializer now rejects only six legacy shutdown dependencies.
Global allocator startup and scheduler-preallocator execution remain open.

The complete campaign passes **111 signed fixtures and three controls**,
including all nine new cases. Both new success domains release all three
strategy mutexes and carriers before C exit, then report
`exit=0 released_blocks=1 remaining_blocks=0`. The remaining owner is the
runtime-lifetime utility mutex. Their observed C heap peak is 456176 bytes.
See the [guest result](../../plans/evidence/erts-alloc-prereqs/guest-result.json)
and [serial capture](../../plans/evidence/erts-alloc-prereqs/serial.txt).

Read-only [disk inspection](../../plans/evidence/erts-alloc-prereqs/disk-inspection.json)
verifies all **138 payloads**, disjoint allocations and the exact persisted
reachable bitmap on the explicit **32 MiB** disk, leaving **15990 free blocks**.
The existing reviewed 128-slot campaign profile, original observation deadlines
and full unfiltered cohort remain in effect. Default capacities and persistent
interruption/recovery qualification are unchanged.

## Common providers and local ownership

Generated upstream Make builds whole `erl_bestfit_alloc.c`,
`erl_goodfit_alloc.c`, `erl_hl_timer.c` and `erl_sched_spec_pre_alloc.c`.
The scheduler preallocator remains byte-identical to the pin; nonnative source
is preserved for all four modules and the modified common stop path. Whole
common strict builds and the actual fixture's C11/`-Wextra`/`-Werror` build pass.

The unwrapped consumer retains the actual strategy constructors, common stop,
timer sizing and scheduler preallocator constructor. All four provider-omission
controls reject their corresponding missing function. The
[symbol capture](../../plans/evidence/erts-alloc-prereqs/retained-symbols.txt)
also confirms the native good-fit callback validator is retained. ELF checks
find no unresolved strong import; only the existing optional weak `getentropy`
probe remains. See [configure](../../plans/evidence/erts-alloc-prereqs/configure-result.json),
[qualification](../../plans/evidence/erts-alloc-prereqs/alloc-prereqs-result.json)
and [commands](../../plans/evidence/erts-alloc-prereqs/commands.json).

Each caller-owned strategy record retains stable instance storage and its
payload through exact worker join. Tags, fixed/thread-specific state and pools
remain disabled; the default system callbacks own backing through the existing
Rust C allocation list. All payload and metadata borrows end before local stop.
Thread-safe allocation does not provide lifetime exclusion for destruction.

Best-fit has no carrier-destruction callback. Good-fit uses a private callback
that updates its auxiliary-carrier range from the already changed carrier list.
It neither allocates nor blocks. Native stop now accepts these strategies while
retaining its unused-block/default-backing/quiescence requirements. Before any
mutation or mutex destruction, good-fit must match the exact private creation
and destruction callback pair. Custom callbacks reject without execution.
The mutex still closes while every carrier remains owned, followed by the known
local release suffix. Stop clears common closed-state fields and the good-fit
auxiliary range; private tree/list/bucket roots may be stale and cannot be
dereferenced or reused afterward.

## Executed coverage and limits

| Case | Executed boundary |
| --- | --- |
| 177 | All three strategies: alignment, zero/NULL semantics, overflow rejection, fragmentation/reuse, extra MBC creation/release, SBC growth/shrink, both carrier transitions, worker resize, exact join and local stop |
| 178 | All three strategies: injected system allocation/resize rejection retains original data/backing/live counts, followed by successful worker handoff and stop |
| 179 | Held good-fit mutex rejects stop before carrier release or instance mutation |
| 180 | Actual live good-fit MBC payload rejects stop before mutation/release |
| 181 | Custom good-fit destruction callback rejects before invocation |
| 182 | Premature best-fit atom formatting takes the bounded native terminal path |
| 183 | Premature good-fit atom formatting on a worker; kernel abort of the exact address space is observed |
| 184 | Invalid timer-type sizing takes the bounded native terminal path |
| 185 | Failed diagnostic output still takes that timer-sizing abort path |

The three valid timer-type size queries execute on startup and a worker,
return stable nonzero aligned sizes and add no C heap owner. This does not
initialize a timer service or schedule a timer. The actual scheduler preallocator
constructor is linked but not executed: it still requires real global allocator
dispatch and progress startup. No replacement allocation table, scheduler,
NIF instance or time getter is synthesized. Fixture guards terminate unexpected
NIF/common-time entry in the local profile.

All seven terminal domains check complete strategy-record snapshots, retained
payload contents, backing and system-free counts, one bounded report attempt,
no C finalizer and real domain abort. Fault injection at the C system allocator
is not an actual kernel mapping failure. This qualifies local plain backing and
these caller contexts, not physical retirement, pooled reclamation or arbitrary
enclosing ERTS locks/IRQ state. The fresh export and full signed campaign pass
without a failed guest repeat; historical failures remain in their own reports.

## Reproduce and remaining boundary

Use clean OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Outputs must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal --native-early-state \
  --native-unicode --native-afit-start --native-poll-wake --native-block-alloc \
  --native-alloc-prereqs --clock-sample-age-ms 5000 \
  --otp-source .dependencies/otp-29.1.2 --picolibc-source .dependencies/picolibc \
  --output /fresh/alloc-prereqs
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/alloc-prereqs --smp 2 --disk-size-mib 32 \
  --resource-policy "$PWD/crates/catten/src/resource_policy/deployment_campaign.rs" \
  --otp-source "$PWD/.dependencies/otp-29.1.2" \
  --picolibc-source "$PWD/.dependencies/picolibc" --output /fresh/alloc-prereqs-guest
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/alloc-prereqs-guest/disk.img --output /fresh/alloc-prereqs-guest/disk-inspection.json
```

| Artifact | SHA-256 |
| --- | --- |
| New common archive | `0640704745881a22ac19063596175e9a67fc5ea59bdf21c5cdda2e2369b66c56` |
| Kernel | `8d3c11f63105e7b4589241f89bcf4f21666b5d84165a0a517c98a1d1d9828761` |
| Signed boot image | `240d5877b79d1ab202bca6a9ef006f56e7614c07206cbf1e081150b320e18285` |
| Final disk | `3cdc8884334c5cf8851561eadc25fecdee528acc0914624428fcf0a6ded4227a` |
| Deployment campaign policy | `3e5ae48ac72a105bfbdde34f92910c7ada8004c7b49c576cb5ee604bf7aad735` |

The retained [global-init consumer](../../plans/evidence/erts-alloc-prereqs/allocator-frontier.c)
still rejects `sys_tty_reset`, `erts_exit_flush_async`, `erl_crash_dump_v`,
`erts_msacc_enabled`, `erts_msacc_key` and `erts_code_ix_finalize_wait`. The
[command](../../plans/evidence/erts-alloc-prereqs/allocator-frontier-command.json)
and [diagnostic](../../plans/evidence/erts-alloc-prereqs/allocator-frontier.txt)
preserve that boundary. It needs a real native exit/shutdown contract; no dummy
provider closes it. Global allocator startup, scheduler preallocation execution,
fixed/tagged/pool profiles, managed progress, NIF/time startup, continuous clock
refresh, full I/O and complete emulator boot remain open. Python compilation,
mode rejection, workspace formatting, whitespace and evidence-hash checks pass.
No capability owner, runtime ABI, persistent format or cleanup family is added.
