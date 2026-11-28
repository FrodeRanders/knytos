# Common ERTS adaptive-fit constructor startup

Qualified 2026-11-29 on `feature/erlang-runtime`, based on `7c95d7a7` plus
the inputs in the [manifest](../../plans/evidence/erts-afit-start/summary.json).

The port now executes actual common adaptive-fit constructors, validates
allocator names before instance resource preparation and creates first carriers
through the native system allocator. It corrects the native fixed-buffer bound
identified in the preceding Unicode step. This is constructor startup; common
allocation/resize/free, stop, atom/literal initialization and full emulator boot
remain open.

The complete repeat passes **81 signed fixtures and three controls**, including
all eleven new domains. The success fixture creates six fresh instances on
startup and a real worker, retains their names/carriers/mutexes through exact
join, and reports `exit=0 released_blocks=13 remaining_blocks=0`. Its observed
C heap peak is 493301 bytes. See the
[guest result](../../plans/evidence/erts-afit-start/guest-result.json) and
[serial capture](../../plans/evidence/erts-afit-start/serial.txt).

Read-only [disk inspection](../../plans/evidence/erts-afit-start/disk-inspection.json)
verifies all **108 payloads**, disjoint allocations and the exact reachable
bitmap on the explicitly selected **32 MiB** disk, leaving **28775 free blocks**.
The campaign retains the reviewed 128-slot deployment policy, original deadlines
and complete cohort. The 16 MiB image default and 64-slot deployment default
remain unchanged. Persistent interruption/recovery is a separate qualification.

## Reproduce

Use clean OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Keep pinned sources under the repository dependency
directory; outputs must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal --native-early-state \
  --native-unicode --native-afit-start --clock-sample-age-ms 5000 \
  --otp-source .dependencies/otp-29.1.2 --picolibc-source .dependencies/picolibc \
  --output /fresh/afit-start
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/afit-start --smp 2 --disk-size-mib 32 \
  --resource-policy "$PWD/crates/catten/src/resource_policy/deployment_campaign.rs" \
  --otp-source "$PWD/.dependencies/otp-29.1.2" \
  --picolibc-source "$PWD/.dependencies/picolibc" --output /fresh/afit-start-guest
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/afit-start-guest/disk.img --output /fresh/afit-start-guest/disk-inspection.json
python3 scripts/tests/test-object-store-format.py
```

## Common build and name bounds

Generated upstream Make builds real adaptive-fit, first-fit, atom, hash, index
and global-literal dependencies. The qualification archive includes those six
objects and the real allocator utility, thread-fatal and allocator objects.
Nine strict whole-module compilations pass; nonnative source is preserved and
atom/hash/global-literal sources remain byte-identical. The actual fixture also
passes the signed C runner's C11/`-Wextra`/`-Werror` policy before campaign build.
Retained consumers exercise real constructor/generic-start/utility linkage;
six omission controls reject adaptive-fit, allocator utility, index, hash,
global literals and native ethread removal. ELF checks retain no unresolved
strong import, with only the existing optional weak `getentropy` probe. See
[configure](../../plans/evidence/erts-afit-start/configure-result.json),
[constructor qualification](../../plans/evidence/erts-afit-start/afit-start-result.json)
and [commands](../../plans/evidence/erts-afit-start/commands.json).

The pinned name-atom builder has a 255-byte buffer but checks prefix length
against `MAX_ATOM_CHARACTERS + sizeof(realloc) - 1` before appending a suffix.
The native path establishes the correct maximum of **248 bytes**: the longest
suffix occupies seven bytes without a copied NUL. It scans at most **249 bytes**
to find the terminator, never formatting a rejected prefix. The generic
constructor checks this before its instance writes, mutex preparation or carrier
creation; the lazy atom-name builder uses the same check before copying. Name
storage remains a stable caller borrow through its last use. The fixture uses
static names and distinct fresh static instances. Strategy-specific private
field preparation precedes entry into the generic constructor.

Native alignment, migration and main-carrier errors, plus uninitialized
adaptive-fit/first-fit info atoms and the linked index-capacity failure, use
bounded common thread-fatal reporting. Main-carrier rejection retains the
prepared instance mutex and prior owners until domain abort. Diagnostics never
scan the rejected name or enter whole-emulator shutdown. Nonnative branches keep
the pinned behavior. First-fit construction/info and index-capacity rejection
are linked dependencies outside this step's runtime execution coverage.

## Runtime and ownership coverage

| Case | Executed boundary |
| --- | --- |
| 145 | Empty, short and exact-fit names on startup and worker; six first carriers, absent-prefix rejection, exact join |
| 146 | Oversized terminated name rejects before instance resource preparation |
| 147 | Worker unterminated 249-byte prefix rejects; accepted worker/argument remain live until domain abort |
| 148 | Misaligned generic instance rejects before dereference |
| 149 | Injected main-carrier rejection retains its prepared, borrowable mutex and prior carrier |
| 150 | Failed diagnostic output still terminates after one report attempt |
| 151 | Injected mutex preparation rejection preserves prior owner and input |
| 152 | Actual adaptive-fit info callback rejects term output before its atoms initialize |
| 153 | Invalid migration configuration rejects before mutex/carrier preparation |
| 154–155 | Null generic instance/input reject before dereference |

The success profile explicitly selects thread-safe instances, 64 KiB main/
smallest/largest carriers, zero tags/fixed-size callbacks, no thread preference
and no carrier pool. It uses real adaptive-fit and default carrier callbacks.
The fixture observes the main carrier/free list, system-carrier statistics,
zero allocated user blocks and live instance mutexes. Configuration bytes stay
unchanged. It never restarts an instance. No prefix reaches `strlen`.

All instance and name storage survives its last observation and worker join.
The common utility mutex, six instance mutexes and six carriers remain in the
existing Rust-owned C allocation list until normal C-runtime exit releases all
13 blocks after worker drain. This is separate from common allocator stop and
supplies no physical-retirement or broader ERTS caller/IRQ qualification.

The ten terminal domains check exact preparation counts, unchanged input and
prior carrier, no instance mutex destruction, one bounded report, no finalizers
and real abort. The carrier-rejection observer borrows the prepared mutex to
prove it remains live. Failure injection acts at fixture link boundaries for
mutex/carrier preparation; this is not a real kernel mapping failure. The
worker rejection also requires the kernel's exact-domain abort observation.
These changes add no capability owner, cleanup family or runtime ABI.

## Explicit test image capacity and failures

The preceding 16 MiB campaign had 430 free blocks. The eleven final signed
fixture ELFs alone require at least **4377 blocks**.
All final payloads and headers plus the standard 16 MiB metadata require at
least **36721 blocks**, exceeding its 32768-block
capacity. The [budget](../../plans/evidence/erts-afit-start/disk-budget.json)
therefore selects 32 MiB explicitly. No 16 MiB guest attempt is presented as
passing or as an extent-selection failure.

The image producer's `--size-mib` and runner's `--disk-size-mib` default to 16
and reject values outside 16--1024 before creating output. Six object-format
host tests pass, including byte-identical default/explicit 16 MiB images, valid
16/32 MiB parser/payload round trips and invalid-size rejection. The same v4
format, extent-selection code and descriptor limits remain in effect. See the
[host validation](../../plans/evidence/erts-afit-start/host-validation.json).

Two earlier preparation failures remain separate. The first export failed its
nonnative-source comparison because a split doubled semicolon left `#endif;`
in the patch; the [rejected patch and source identities](../../plans/evidence/erts-afit-start/failed-source-preservation/summary.json)
remain retained. The corrected patch preserves the original doubled semicolon
inside the nonnative branch. A later campaign failed fixture compilation under
`-Wextra` because OTP's positional default initializer omits optional callback
fields. The [failed result](../../plans/evidence/erts-afit-start/failed-fixture-build/guest-result.json),
[fixture source](../../plans/evidence/erts-afit-start/failed-fixture-build/fixture.c)
and [diagnostic](../../plans/evidence/erts-afit-start/failed-fixture-build/fixture-build.txt)
remain retained. Neither attempt launched a guest or supplies runtime evidence.
The fixture now uses an explicit designated configuration, and qualification
checks the actual C11 fixture policy before the full campaign. The passing run
uses a fresh export with matching final source identities.

## Artifact identities and remaining gates

| Artifact | SHA-256 |
| --- | --- |
| Constructor archive | `a17ed1bfcc37f166ecc8659dc625c5683a66678be4fd73f0052b569e28b7717b` |
| Kernel | `a1c6a134e611e4c19d7c384068e220e59bdf1ce323944eaf29c81466f9e69a8c` |
| Signed boot image | `dc4c43b57829052e530e4797065691b67ed396135801c64f9c5f2d99b0e24b45` |
| Final disk | `dcca0ef23666e4e70d6dbc5a4ba61270b146976eb2494a8bbdf959a49d2c6cdc` |
| Explicit deployment policy | `3e5ae48ac72a105bfbdde34f92910c7ada8004c7b49c576cb5ee604bf7aad735` |

The [manifest](../../plans/evidence/erts-afit-start/summary.json) covers source,
archive, consumer, signed fixtures and retained evidence. Python compilation,
mode/size rejection, workspace formatting and diff whitespace checks pass.

Common allocation/resize/free and `erts_alcu_stop` remain separate: linking
normal stop still reaches the unimplemented common I/O interrupt dependency.
The retained [stop consumer](../../plans/evidence/erts-afit-start/stop-consumer.c),
[command](../../plans/evidence/erts-afit-start/stop-command.json) and
[link diagnostic](../../plans/evidence/erts-afit-start/stop-dependency.txt)
record `undefined symbol: erts_check_io_interrupt` through
`erts_sched_finish_poke`.
Pooling/migration, atom/global-literal initialization, full allocator dispatch,
scheduler/progress startup and complete emulator boot remain open. The actual
atom/hash/index/literal objects provide linkage here; their initialization and
term-returning info paths remain outside executed coverage, except the explicit
pre-initialization rejection. Continuous clock refresh and refresh ownership
remain unchanged gates in the living M5 plan.
