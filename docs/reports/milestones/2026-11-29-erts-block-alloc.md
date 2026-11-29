# Native ERTS common local block allocation

Qualified 2026-11-29 on `feature/erlang-runtime`, based on `18038ca9` plus
the inputs in the [manifest](../../plans/evidence/erts-block-alloc/summary.json).

Actual common `erts_alcu_alloc_ts`, `erts_alcu_realloc_ts` and
`erts_alcu_free_ts` now execute on local thread-safe adaptive-fit instances
using native system backing. Whole real NIF, time-supervisor and timer-wheel
modules close their retained link dependencies. The native OS assertion boundary
and two monotonic-regression branches retain complete owners through bounded
diagnostics and domain abort. Global allocator dispatch/startup and initialized
NIF/time state remain separate gates.

The complete campaign passes **102 signed fixtures and three controls**,
including all eight new cases. Both success domains report
`exit=0 released_blocks=1 remaining_blocks=0` after explicit block release,
exact worker join and local allocator stop. The one remaining C owner is the
runtime-lifetime utility mutex. Their observed C heap peak is 287123 bytes.
See the [guest result](../../plans/evidence/erts-block-alloc/guest-result.json)
and [serial capture](../../plans/evidence/erts-block-alloc/serial.txt).

Read-only [disk inspection](../../plans/evidence/erts-block-alloc/disk-inspection.json)
verifies all **129 payloads**, disjoint allocations and the exact persisted
reachable bitmap on the explicit **32 MiB** disk, leaving **20246 free blocks**.
The existing reviewed 128-slot campaign profile and original observation
deadlines remain in effect, with no case filtering. Default capacities and
persistent interruption/recovery qualification are unchanged.

## Linkage and native terminal boundaries

Generated upstream Make builds whole common `erl_nif.c`, `erl_time_sup.c` and
`time.c`, plus native `erts_assert.o`. The NIF and timer-wheel sources remain
byte-identical to OTP 29.1.2. Nonnative time-supervisor behavior is preserved.
The native vector header includes its own `stddef.h`; the retained consumer
includes `erl_nif.h` before `sys.h`. Whole common strict builds and native/fixture
C11/`-Wextra`/`-Werror` builds pass.

The unwrapped consumer retains actual block APIs and the assertion boundary.
All four provider-omission controls reject their respective missing functions.
The [symbol capture](../../plans/evidence/erts-block-alloc/retained-symbols.txt)
also confirms the real NIF getter, monotonic getter, timer-wheel setter and
native diagnostic are retained. ELF checks find no unresolved strong imports;
only the existing SDK optional weak `getentropy` probe remains. See
[configure](../../plans/evidence/erts-block-alloc/configure-result.json),
[qualification](../../plans/evidence/erts-block-alloc/block-alloc-result.json)
and [commands](../../plans/evidence/erts-block-alloc/commands.json).

`erl_assert_error` implements the OS boundary corresponding to upstream Unix
and Win32 implementations, delegating to the existing bounded ethread report
and abort. The common supervisor's runtime and OS monotonic-regression branches
retain the original assertion check and route native errors through one bounded
write containing both signed 64-bit values. Formatting handles `INT64_MIN`
without signed overflow. Failed output still aborts. Neither path invokes
uninitialized emulator shutdown, C finalizers or failing-stack cleanup.

## Runtime profile and coverage

The caller owns stable instance/name storage and each block, using the actual
nonfixed standard allocation type with tags disabled, no pool and default
system callbacks. No global allocator table, scheduler, NIF instance or time
getter is synthesized. Fixture entry guards terminate unexpected NIF/common-time
calls; those providers remain uninitialized and unused in this local profile.
The separate unwrapped consumer proves real link closure, not NIF/timer startup.

| Case | Executed boundary |
| --- | --- |
| 169 | Alignment, zero/NULL semantics, overflow rejection, fragmentation/reuse, extra MBC creation/release, SBC growth/shrink, both carrier transitions, worker resize, exact join and local stop |
| 170 | Injected system allocation/resize rejection and oversized resize preserve original data, backing and live count; successful handoff/stop follows |
| 171–172 | Actual live MBC/SBC payloads reject stop before instance mutation or release |
| 173 | Real native OS assertion retains the block, carrier, mutex and complete instance snapshot |
| 174 | The same assertion on a real worker; kernel abort of that exact address space is observed |
| 175 | Runtime monotonic diagnostic helper preserves `INT64_MAX` and `INT64_MIN` exactly |
| 176 | OS monotonic diagnostic helper checks the same full-width values and aborts after injected output failure |

Success paths free the worker's resized block only after exact join ends the
complete allocator/block borrow. All payloads and metadata borrows end before
local stop, which releases the mutex and carriers before normal C exit. Thread
safety serializes block operations; destruction still requires external lifetime
exclusion. The stopped instance cannot be reused.

All six terminal domains check unchanged allocator bytes, block contents,
backing count and system-free count, one bounded report attempt, no finalizer
and real domain abort. System allocation/resize injection is not an actual
kernel mapping failure. Monotonic helper tests do not reverse a clock in an
initialized supervisor; the two common error branches are compiled and linked.
This qualifies local C backing and these caller contexts, not physical
retirement, pooled reclamation or arbitrary enclosing ERTS locks/IRQ state.

An early terminal fixture build was correctly rejected for C TLS. Its
[exact source](../../plans/evidence/erts-block-alloc/failed-tls-fixture.c) and
[raw diagnostic](../../plans/evidence/erts-block-alloc/failed-tls-build.txt)
remain separate. The corrected fixture uses static test-only recursion state;
each fatal case has one reporter and its other thread only joins. Ad-hoc probes
against the older export also encountered a missing new declaration and
forced-include macro redefinitions; those original raw captures were not
retained. The final fresh export matches all source/library hashes. The full
signed campaign passed without a failed guest repeat.

## Reproduce and remaining gates

Use clean OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Outputs must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal --native-early-state \
  --native-unicode --native-afit-start --native-poll-wake --native-block-alloc \
  --clock-sample-age-ms 5000 --otp-source .dependencies/otp-29.1.2 \
  --picolibc-source .dependencies/picolibc --output /fresh/block-alloc
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/block-alloc --smp 2 --disk-size-mib 32 \
  --resource-policy "$PWD/crates/catten/src/resource_policy/deployment_campaign.rs" \
  --otp-source "$PWD/.dependencies/otp-29.1.2" \
  --picolibc-source "$PWD/.dependencies/picolibc" --output /fresh/block-alloc-guest
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/block-alloc-guest/disk.img --output /fresh/block-alloc-guest/disk-inspection.json
```

| Artifact | SHA-256 |
| --- | --- |
| New common/native archive | `75fedf26b441775889e5d0033206f6c2a443f288f9bbfbf11fffa3deed80ff16` |
| Kernel | `b0608c43e7e34e0389b043d50bb0d2dd57ac24b68fc0a22ea19f5c4d339ab998` |
| Signed boot image | `c2376f98064190a4025604d42b61038664fe5a578ebc2698202f1a9bfa1a5945` |
| Final disk | `1d508fee55d1217c341d57af412095498255081757591cfdc2d4feb689e2b302` |
| Deployment campaign policy | `3e5ae48ac72a105bfbdde34f92910c7ada8004c7b49c576cb5ee604bf7aad735` |

The [global-init consumer](../../plans/evidence/erts-block-alloc/allocator-frontier.c)
still rejects twelve unresolved dependencies: timer sizing, best/good-fit
constructors, scheduler-specific preallocation and emulator shutdown/MSACC/code
index providers. The [command](../../plans/evidence/erts-block-alloc/allocator-frontier-command.json)
and [diagnostic](../../plans/evidence/erts-block-alloc/allocator-frontier.txt)
retain that frontier; global initialization was not executed. Full allocator
dispatch, fixed/tagged/pool profiles, managed progress, NIF/time startup,
continuous clock refresh, full I/O and complete emulator boot remain open.
Python compilation, mode rejection, workspace formatting and whitespace checks
pass. No runtime ABI, persistent format or cleanup family is added.
