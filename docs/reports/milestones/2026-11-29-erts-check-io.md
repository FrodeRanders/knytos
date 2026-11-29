# Common check-I/O initialization and native poll API

2026-11-29, based on `ebe24b71` plus the source and artifact identities in the
[manifest](../../plans/evidence/erts-check-io/summary.json).

The unfiltered native SMP campaign passes **142 signed fixtures and three
negative controls**. All **169 persisted payloads**, disjoint allocations and
the exact reachable bitmap verify on the existing explicit 48 MiB disk,
leaving **27320 free blocks**. Strict compilation, thirteen provider omissions,
95 runtime/C ABI host tests and four serial-observation tests pass.

Actual `erts_init_check_io` now executes after the qualified allocator/errno
prefix. All eight upstream poll API functions have native implementations for
the restricted timer-source profile. The common driver dispatcher, managed
pollers and finite ERTS-clock deadlines remain unsupported. Official ERTS has
not booted the complete VM or executed a BEAM module.

## Common initialization and custody

The generated configure header explicitly selects `ERTS_KNYTOS_CHECK_IO`.
Generated emulator Make rules select real common `erl_check_io.o` and native
`erts_poll_native.o`. The former standalone event-wake adapter stays in its
separate prerequisite archive; it does not replace common poll-thread records.
Non-contiguous 64-bit source tokens carry observation identity, never capability
authority or reusable Unix descriptors. No foreign poll backend is selected.

A private canonical argument vector selects one pollset, one poll-thread record
and disabled scheduler polling. Role, phase, allocator publication and arguments
are checked before upstream parsing mutates state. Actual common code creates
the pollset/thread vectors, 512 result slots, 128 driver-event mutexes, one
mutex-backed preallocation spinlock and a 1024-slot hash with sixteen mutexes.
That is 145 mutex constructions. One configured poll-thread record does not
mean a managed ERTS thread has been spawned.

The C wrapper retains the Rust-owned timer backend, its sole CQ-zero lease,
source interest and stable terminal results together. Eight metadata slots bound
pending and cached sources combined. A vacant slot is prepared before timer
submission; admission rejection preserves prior accepted work and output.
Terminal values are observed through actual Rust `Completion` owners. Ring
records remain hints rather than completion or successor identity.

ADD/MOD arm one-shot input interest. DEL removes interest without cancelling
the timer. Unselected terminal values stay in their original source slots;
rearming can observe the same stable value without replaying submission.
Individual close requires deselection and uses actual local-timer cancellation
for pending sources. These first sources have no borrowed buffer or remote loan.

Startup owns source mutation and waiting. Workers borrow the actual common
poll-thread record only for interruption, retaining that borrow through exact
join. Terminal backend close follows those joins, cancels remaining timers and
ends the CQ lease. The closed outer wrapper remains alive because common thread
records still reference it. Common vectors, tables and locks remain in the
runtime-lifetime graph until ordinary C heap disposal. Constructor failure
retains the complete partial graph through one bounded diagnostic and domain
abort, without finalizers, failing-stack teardown or replay.

Only the no-timeout and infinite-timeout sentinels are supported. Finite
deadlines belong to ERTS's time-supervisor axis and reject with `ENOTSUP` before
output or source mutation. Managed participants likewise reject. CQ waiter
admission rejection maps to `ENOMEM`, outside upstream's immediate `EAGAIN`
restart path. Common `erts_check_io` dispatch terminates before accessing
uninitialized managed or driver state. These are explicit integration gates;
no dummy participant, clock or driver provider reports success.

Poll memory information includes the actual typed C wrapper and Rust backend
bytes. It excludes allocator overhead and kernel records. Debug selected-event
arrays report unknown (`ERTS_POLL_EV_NONE`) because opaque tokens cannot index
a contiguous Unix FD array.

## Executed probes

| Case | Contract exercised |
| --- | --- |
| 210 | Actual common initialization and record association; one-shot input, rearming, unselected result retention, DEL without cancellation, explicit cancellation, stale token rejection, eight-source capacity, finite-deadline rejection with unchanged outputs, worker interruption, exact join and terminal stop |
| 211 | Repeat initialization rejected before mutation; complete graph retained |
| 212 | Worker initialization rejected before startup-owned state access; main captures the retained graph after worker setup and before releasing its gate |
| 213 | Fourth driver-mutex constructor rejects; three prepared driver locks and original backing retained |
| 214 | Injected C ABI backend constructor rejection before operation acceptance; complete common prefix retained |
| 215 | Invalid private profile rejected before common parsing or constructors |
| 216 | Common dispatch rejects before managed/driver access while an accepted timer remains retained |

Case 214 is a wrapped preacceptance constructor rejection, not a kernel mapping
or allocator fault injection. The failure snapshots and C block counts witness
terminal retention; they are not physical-domain retirement receipts. Complete
common source and native/fixture compilation use strict warnings. Native-only
C23 adjustments supply mutable diagnostic scratch, a correctly typed hash
callback and scoped unused declarations. Nonnative source/header preservation
remains checked.

An unwrapped consumer retains actual common initialization, record association,
interruption and all eight poll API references. Four new provider omissions
reject native, common, bootstrap and C ABI absence. The C ABI omission roots
`knytos_c_main` independently so missing `_start` cannot hide the consumer behind
section collection. Only the pre-existing optional weak entropy import remains.
The separate global allocator qualification retains its nine omission controls.

The seven new probes and eleven base images pass the focused campaign with
three negative controls. The full unfiltered campaign then passes all 142
fixtures with the same three controls. All 18 C ABI and 77 runtime host tests
pass, along with four complete-record observation tests. Workspace formatting,
Python compilation and whitespace checks pass. Case 210 reports
`released_blocks=167 remaining_blocks=0 heap_peak=673995 sampled_stack=1504`.
These are C allocation disposal and sampled usage witnesses, not a maximum
stack bound or physical-domain retirement proof.

The success probe emits INFO `erts.io` through the checked C structured logger.
Existing kernel LP/ASID/timestamps and `c.runtime` exit/abort records remain in
the common console. Constructor/dispatch failures retain the bounded emergency
path. No capture, subscription, local file sink or network export is added;
the [logging plan](../../plans/userspace-logging.md) retains those stages.

## Development captures

Three host qualification failures are retained separately from the passing
export. No guest executed in these failed exports:

- The old descriptor negative control expected `WANT_NONBLOCKING` to reject
  even with the newly selected feature. Its original platform builder, header,
  accepted empty diagnostic, consumer and configure output are retained. The
  control now undefines the feature after `config.h` and still requires the
  unsupported-descriptor diagnostic when that feature is absent.
- The initial retained consumer named a pointer `info`, colliding with the
  upstream global declaration. The original source, commands and compiler
  diagnostic are retained; the pointer is now `poll_info`.
- A mixed native/Win32 conditional prevented literal `unifdef` normalization
  from establishing nonnative preservation. The original header and configure
  failure remain. Explicit native-only branches now pass the original
  preservation check; the check was not weakened.

Review also corrected an unexecuted fixture count from 144 to 145 after tracing
the preallocation spinlock's mutex implementation. Both focused and final
campaign builds use 145. The focused export's configure fixture hash predates
that correction; its actual guest build manifests identify the executed source.
The final immutable export and full campaign use matching final source hashes.
An earlier development export also preceded the dispatch rejection guard; it
is not a qualified artifact. Original strict prototype warning captures were
not retained separately after fixing the native-only declarations; no claim of
preserved original compiler output is made for those iterations.

## Reproduction and artifacts

Use the full configure chain from the
[pollset report](2026-11-29-erts-pollset.md#reproduction-and-artifacts), adding
`--native-check-io` after `--native-pollset`, with the same 5000 ms sample-age
policy and fresh output directory. Then run the complete cohort:

```sh
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/erts-check-io --smp 2 \
  --resource-policy crates/catten/src/resource_policy/deployment_campaign_256.rs \
  --disk-size-mib 48 --otp-source /path/to/otp-29.1.2 \
  --picolibc-source /path/to/picolibc --output /fresh/erts-check-io-run
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/erts-check-io-run/disk.img --output /fresh/disk-inspection.json
```

The runner uses the bundled AArch64 service builder and assembly-section checks.
Default disk/deployment capacities, ABI versions, clock policy and observation
deadlines remain unchanged. The existing reviewed campaign profile and 48 MiB
disk are selected before execution. The object store uses the corrected v4
extent selector, with no split cohort or increased extent limit.
Read-only inspection verifies all 169 payload hashes, allocation disjointness
and the exact reachable bitmap, leaving 27320 free 512-byte blocks.

The [configure result](../../plans/evidence/erts-check-io/configure-result.json),
[check-I/O qualification](../../plans/evidence/erts-check-io/check-io-result.json),
[commands](../../plans/evidence/erts-check-io/commands.json) and
[guest result](../../plans/evidence/erts-check-io/guest-result.json) retain source
identities, provider controls and execution evidence. Build manifests identify
pre-signing ELFs; guest image hashes identify the executed signed images.
The manifest records both explicitly. Failed and focused captures remain
separate from the final campaign.

Next work must integrate the real time-supervisor mapping and managed poller
ownership, then source-specific driver/IPC/socket operations with their complete
buffer, root and charge lifetimes. Initialized check-I/O and timer interest do
not qualify those operations, full ERTS startup, coordinated halt or physical
retirement.
