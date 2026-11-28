# Common ERTS Unicode prerequisite

Qualified 2026-11-29 on `feature/erlang-runtime`, based on `3389f30c` plus
the inputs in the [manifest](../../plans/evidence/erts-unicode/summary.json).

The native profile builds the whole pinned `erl_unicode.c` unchanged and
executes its UTF-8 analyzers and caller-owned list constructor on startup and a
real ERTS worker. This supplies the Unicode dependency of atom insertion without
initializing an atom table, process heap or replacement allocator dispatch.
Full allocator, scheduler and emulator startup remain open.

The complete fresh campaign passes **70 signed fixtures and three controls**
with the reviewed 128-slot deployment campaign profile. The new Unicode domain
passes every scalar/surrogate check on both participants, exact join and
`exit=0 released_blocks=0 remaining_blocks=0`. Its observed C heap peak is 730
bytes, including fixture threading. See the
[guest result](../../plans/evidence/erts-unicode/guest-result.json) and
[serial capture](../../plans/evidence/erts-unicode/serial.txt).

Read-only [disk inspection](../../plans/evidence/erts-unicode/disk-inspection.json)
verifies all **97 payloads**, disjoint allocations and exact equality between
the persisted bitmap and reachable metadata/header/payload blocks on the
unchanged **16 MiB** store, leaving **430 free blocks**. There is no case
filtering or deadline extension. Persistent interruption/recovery remains a
separate qualification.

## Reproduce

Use OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Keep clean pinned checkouts under `.dependencies/otp-29.1.2`
and `.dependencies/picolibc`. Outputs must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal --native-early-state \
  --native-unicode --clock-sample-age-ms 5000 \
  --otp-source .dependencies/otp-29.1.2 --picolibc-source .dependencies/picolibc \
  --output /fresh/unicode
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/unicode --smp 2 \
  --resource-policy "$PWD/crates/catten/src/resource_policy/deployment_campaign.rs" \
  --otp-source "$PWD/.dependencies/otp-29.1.2" \
  --picolibc-source "$PWD/.dependencies/picolibc" --output /fresh/unicode-guest
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/unicode-guest/disk.img --output /fresh/unicode-guest/disk-inspection.json
```

## Build and runtime coverage

Generated upstream Make builds actual `erl_unicode.o`; a second whole-module
compilation uses strict preflight flags. The source is byte-identical to the
pin. Function/data sections and ordinary linker GC retain the selected helpers;
this establishes their dependency closure, not closure for every Unicode BIF.
The retained consumer links actual `erts_analyze_utf8`, `erts_analyze_utf8_x`
and `erts_make_list_from_utf8_buf`. Omitting the archive rejects all three.
ELF checks accept no unresolved strong import; only the SDK's existing optional
weak `getentropy` probe remains. See the
[configure result](../../plans/evidence/erts-unicode/configure-result.json),
[Unicode result](../../plans/evidence/erts-unicode/unicode-result.json),
[commands](../../plans/evidence/erts-unicode/commands.json) and
[omission diagnostic](../../plans/evidence/erts-unicode/without-unicode.txt).
Selecting Unicode without native early state also rejects before export.

The fixture calls both analyzers over all 1112064 Unicode scalars and all 2048
prohibited surrogate encodings on startup and again on the worker. Noncharacters
are accepted as scalars, independently of locale. It checks every non-ASCII
lone leading byte, selected overlong/invalid continuation and out-of-range
encodings, each proper prefix of two/three/four-byte samples, empty input,
Latin-1 counts and exact consumed/error positions. Short prefixes follow OTP's
size-first incomplete classification.

Mixed-width character limits and the 255-character atom boundary distinguish
complete input from a valid prefix with remaining input. One-character scan
budgets resume solely from the returned byte position without replaying an
accepted prefix. Character-limit termination takes precedence over budget
decrement, matching the common API.

Only validated, nonempty UTF-8 reaches the list constructor. The fixture owns
sufficient stack words, checks each suffix's codepoints/counts, byte consumption,
heap-pointer advancement, tail and surrounding sentinels, and retains the words
through their last observation. Startup retains its worker argument through
exact join. Helpers leave the participant's C heap count unchanged; fixture
thread shutdown/event cleanup leaves zero blocks. These synchronous plain-byte
borrows add no capability owner, registration, cleanup family or runtime ABI.
Unicode initialization, BIFs, normalization and filename conversion are not
executed. Atom-table creation, allocator constructors/full startup, progress
registration/reclamation and full emulator boot remain open. The living
[plan](../../plans/erlang-runtime-port.md) records the constructor name-buffer
bound that must be corrected and tested before enabling that path.

## Separate failed attempt

The first campaign stopped before building its first fixture or launching a
guest: Picolibc's temporary checkout failed `git rev-parse HEAD` with
`not a git repository`. Both temporary pinned checkouts had incomplete Git
metadata, including missing `HEAD`, when inspected around local midnight.
The removal cause is not established. The
[failed result](../../plans/evidence/erts-unicode/failed-source-loss/guest-result.json),
[build diagnostic](../../plans/evidence/erts-unicode/failed-source-loss/c-hello-build.txt)
and [source observations](../../plans/evidence/erts-unicode/failed-source-loss/summary.json)
remain separate; this attempt supplies no runtime or disk qualification.

Both sources were freshly cloned under the repository dependency directory,
verified clean at the exact pins, and qualified again into a fresh export.
The rebuilt Unicode archive matches the first export's hash. Generated libc
caches tied to the old paths were moved aside before rebuilding. The complete
passing guest uses that fresh export and restored sources. Neither failed
attempt nor older default-profile capacity failure is relabeled passing.

## Artifact identities

| Artifact | SHA-256 |
| --- | --- |
| Common Unicode archive | `2dcd11e2bc81a5b028d9fe66ab15a71bc36240118e8c138bf85759c329ff723d` |
| Kernel | `937f4934e5e114a0df53809c47c25d9eea4e88f9a610d4f831f0fc75612e79e5` |
| Signed boot image | `8601583c8fc7284561a89179ef45537dbe0ca68f40b1d467cd1a981a84a852ae` |
| Final disk | `55991a2a86f8bc96f11e87e1fc63bfb8710ab84fb68ca2537bc61f1d79f52f3d` |
| Explicit deployment campaign policy | `3e5ae48ac72a105bfbdde34f92910c7ada8004c7b49c576cb5ee604bf7aad735` |

The [manifest](../../plans/evidence/erts-unicode/summary.json) records source,
archive, consumer, fixture and evidence identities. Python compilation,
mode rejection, `cargo fmt --all -- --check` and `git diff --check` pass.
