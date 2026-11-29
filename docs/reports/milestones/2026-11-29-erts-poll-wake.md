# Native ERTS poll wake and local allocator stop

Qualified 2026-11-29 on `feature/erlang-runtime`, based on `73390f48` plus
the inputs in the [manifest](../../plans/evidence/erts-poll-wake/summary.json).

The native platform now implements `erts_check_io_interrupt` with an owned
native event and registered private-CQ waiting. Actual common scheduler poke
reaches that owner, and actual common stop releases quiescent local adaptive-fit
carriers. Busy mutex destruction now occurs while all carriers remain owned.
Full descriptor/driver I/O, poll-thread association, pooled/deferred reclamation
and complete ERTS startup remain open.

The complete campaign passes **94 signed fixtures and three controls**, including
all thirteen new cases. Both success domains execute common stop on startup
and a real worker, release all three instance mutexes and carriers before exit,
and report `exit=0 released_blocks=1 remaining_blocks=0`: the sole remaining C
owner is the runtime-lifetime utility mutex. Their observed C heap peak is
247376 bytes. See the [guest result](../../plans/evidence/erts-poll-wake/guest-result.json)
and [serial capture](../../plans/evidence/erts-poll-wake/serial.txt).

Read-only [disk inspection](../../plans/evidence/erts-poll-wake/disk-inspection.json)
verifies all **121 payloads**, disjoint allocations and the exact persisted
reachable bitmap on the explicit **32 MiB** disk, leaving **23611 free blocks**.
The existing reviewed 128-slot campaign profile and original observation
deadlines remain in effect, without case filtering. Default image/deployment
capacities and persistent interruption/recovery qualification are unchanged.

## Reproduce

Use clean OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Outputs must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal --native-early-state \
  --native-unicode --native-afit-start --native-poll-wake \
  --clock-sample-age-ms 5000 --otp-source .dependencies/otp-29.1.2 \
  --picolibc-source .dependencies/picolibc --output /fresh/poll-wake
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/poll-wake --smp 2 --disk-size-mib 32 \
  --resource-policy "$PWD/crates/catten/src/resource_policy/deployment_campaign.rs" \
  --otp-source "$PWD/.dependencies/otp-29.1.2" \
  --picolibc-source "$PWD/.dependencies/picolibc" --output /fresh/poll-wake-guest
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/poll-wake-guest/disk.img --output /fresh/poll-wake-guest/disk-inspection.json
```

## Native interrupt ownership and linkage

Generated upstream Make selects `erts_poll_wake.o` in the native platform object
list. Native and fixture C11/`-Wextra`/`-Werror` compilation passes; common
qualification repeats all nine archive-object strict builds and verifies
nonnative source preservation. Retained consumers link actual native
init/wait/close/interrupt, common scheduler poke and common allocator stop.
Three omission controls reject the native implementation, common archive and
ethread. ELF checks retain no unresolved strong import; only the existing SDK
optional weak `getentropy` probe remains. See
[configure](../../plans/evidence/erts-poll-wake/configure-result.json),
[poll-wake qualification](../../plans/evidence/erts-poll-wake/poll-wake-result.json)
and [commands](../../plans/evidence/erts-poll-wake/commands.json).

The caller-owned native poll-thread holder owns one ethread event. Its C backing
and the waiter's private CQ remain owned by the existing Rust runtime. Init
prepares the sole fallible event locally before publishing into zeroed storage;
rejection leaves the holder empty. A live holder is never copied or adopted
twice. It stays live through every producer/waiter borrow. Close requires
exclusive lifetime access after joins, empties the holder on success and
preserves it on `EBUSY`. The NULL-thread interrupt behavior follows the upstream
interface. Non-NULL invalid interruption terminates through bounded diagnostics.

Set latches until clear, including wake-before-wait. The native event registers
and observes readiness under its producer guard, releases that guard before
notification, and retains one monotonic deadline across unrelated CQ hints.
The adapter rounds positive nanoseconds up to milliseconds through the existing
ethread wait. Interrupts provide hints; callers reset and recheck the actual
resource before waiting. No driver I/O completion or reclamation authority is
inferred from an interrupt. Indefinite waits have an arranged producer and
terminal path.

The fixture calls real `erts_sched_finish_poke` with a caller-owned sleep-info
argument containing the real wake holder and the poll-sleep flag. This exercises
the common-to-native call chain without installing a scheduler or managed
thread-progress participant. Eight bounded fixture pauses inject unrelated CQ
hints; they do not establish waiter registration. The 100 ms native wait keeps
its original budget, and later cross-worker payload publication wakes the
indefinite wait. Exact join ends all producer/argument borrows before close.

## Common local stop and rejection coverage

Native stop requires externally established quiescence, an unused local
adaptive-fit instance, default system callbacks and no pooled/deferred/fixed/
thread-specific or custom release-callback state. It checks pending pool roots
and all allocator live-block counters before any release. These guards diagnose
state; they do not replace caller synchronization or prove arbitrary concurrent
block/metadata borrows have ended.

The mutex is destroyed while every carrier remains owned. A busy failure leaves
the instance's stopped flag and carriers unchanged. After successful destruction,
the known local release suffix sets the stopped fence and releases each carrier
through its actual default callback, then clears the main-carrier pointer.
The fixture checks this order at the real mutex/free boundaries, immediate
C-owner count reductions, empty lists and the closed mutex. The global utility
mutex remains live until normal C exit after worker drain. This qualifies local
plain-memory release, not physical retirement or arbitrary enclosing ERTS locks,
IRQ contexts or custom backend callbacks.

| Case | Executed boundary |
| --- | --- |
| 156 | Latched interrupt, timeout rounding, unrelated hints, real common poke, worker publication, exact join and local stop |
| 157 | Injected event preparation rejection and busy-close preservation, followed by the successful handoff/stop sequence |
| 158 | Invalid interruption rejects with the original wake/carriers retained |
| 159 | Injected worker wait rejection terminates rather than becoming a timeout; kernel exact-domain abort is observed |
| 160–161 | Injected signal/reset failures preserve the prior interrupt state and owner |
| 162 | Held instance mutex rejects stop before any carrier release |
| 163 | Injected live-block counter for another allocator index rejects before release |
| 164 | Repeated stop retains its stopped state and every other owner |
| 165–167 | Injected pooled/deferred/backend markers reject before release |
| 168 | Failed diagnostic output still takes the busy-stop terminal path |

All eleven fatal domains check unchanged target bytes, the prior carrier,
exact mutex/free counts, the original wake owner and state, one report attempt,
no finalizer and real domain abort. Fault injection is at native C ABI boundaries
or private metadata markers. Busy close is injected; an actual active-waiter
close is not independently forced here. The live-block marker is not an actual
payload allocation, and the pool/deferred markers represent no distributed
work. Preparation injection is not a real kernel mapping failure. This adds no
kernel capability owner, cleanup family or syscall ABI.

A targeted development C11 probe initially encountered unused-parameter
warnings from pinned inline headers; the two warning exclusions are scoped only
to those includes. Its original raw capture was not retained. The final native
and fixture strict logs are retained. The final signed campaign passed without
a failed guest repeat; historical failures from earlier steps remain separate.

## Artifact identities and remaining gates

| Artifact | SHA-256 |
| --- | --- |
| Native wake archive | `13aaa87770a7b881543b319332c30a418261fc6aaf9a1039e9a22fbe04b87633` |
| Kernel | `c2fd84ad35d37ab0b1e2464986b1e27265199c567fb66c1e430000ac3731d49f` |
| Signed boot image | `9b3ac2a31e2e5ec382dbf85d84e4e7f48228f3a61fbe5d8ad6576cc54fb108ba` |
| Final disk | `d735a7a56f2d335f5d09d835d1b598a3dd88e5698a269447d2322cd67190d375` |
| Deployment campaign policy | `3e5ae48ac72a105bfbdde34f92910c7ada8004c7b49c576cb5ee604bf7aad735` |

The [manifest](../../plans/evidence/erts-poll-wake/summary.json) records source,
archive, consumer, signed fixture and evidence identities. Python compilation,
mode rejection, workspace formatting and whitespace checks pass.

The retained [full-I/O consumer](../../plans/evidence/erts-poll-wake/io-frontier.c),
[command](../../plans/evidence/erts-poll-wake/io-frontier-command.json) and
[diagnostic](../../plans/evidence/erts-poll-wake/io-frontier.txt) still reject
missing `erts_check_io` and `erts_create_pollset_thread`. This step implements
interrupt ownership, not descriptor/driver readiness or standard poll-thread
association. The native sys header still rejects `WANT_NONBLOCKING`.
Pooled/deferred reclamation, managed progress, actual block allocation/resize/
free, full allocator dispatch/startup, continuous clock refresh and complete
emulator boot remain separate gates in the living M5 plan.
