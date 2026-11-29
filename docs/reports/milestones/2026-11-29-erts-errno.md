# Common ERTS errno initialization and native signed formatting

Based on `2974feda` and the source identities in the
[manifest](../../plans/evidence/erts-errno/summary.json), 2026-11-29.
The complete fresh campaign passes **127 signed guest fixtures and three
controls**, without filtering. Cases 198–201 qualify the new errno paths; the
corrected record observer also passes the existing poll-handoff case. The
successful errno domain releases **22 C blocks with zero remaining**, a
**659360-byte heap peak** and a **1024-byte sampled startup stack**. A sampled
stack is not a bound. See the [guest result](../../plans/evidence/erts-errno/guest-result.json)
and [serial capture](../../plans/evidence/erts-errno/serial.txt).

The real early-init prefix now calls `erts_errno_init` after global allocator
publication. Whole common `erl_errno_str.c` supplies its permanent cache and
stable uncommon-name strings using the real typed allocator and hash module.
The actual late errno initializer prepares a native read/write lock after
native thread late setup. Two workers execute shared uncommon-name lookups and
hash growth, preserving returned pointers through exact joins.

This integration exposed a native common-formatter defect: `INT_MIN` became
`errno_-18446744071562067968` instead of `errno_-2147483648`. Native signed
formatting now obtains magnitudes in unsigned arithmetic for all supported
variadic signed widths and both signed-word helpers. The unmodified control
rejects signed minimum negation under UBSan; all seven corrected limit modes
pass. Nonnative source remains preserved.

Read-only [disk inspection](../../plans/evidence/erts-errno/disk-inspection.json)
verifies **154 payloads**, disjoint allocations and the exact reachable bitmap
on the explicit **32 MiB** disk, leaving **6301 free blocks**. The reviewed
128-slot deployment profile, two CPUs and original 180-second boot / 60-second
case deadlines remain unchanged. Defaults remain 64 deployment slots and a
16 MiB disk; persistent interruption/recovery qualification is unchanged.

## Startup and ownership contract

`--native-errno` requires `--native-global-alloc`. The native common prefix marks
global allocator setup complete, then executes the original errno cache
initializer. No substitute error table, provider global or native malloc
fallback is installed. Cached names include actual platform aliases; uncommon
values use the real permanent hash and typed allocation.

Early and late initializers check startup identity before mutable phase state
and fence each attempt before preparation. Unprepared lookup rejects instead
of implicitly initializing an unsafe native cache. Startup can resolve names
before workers exist. After native `ethr_late_init`, the fixture calls actual
`erts_errno_late_init`; release publication follows complete lock preparation.
A worker acquires that publication before reading any mutable common errno
state. Repeated late initialization rejects before lock mutation/replacement.
This is a selected native sequence, not execution of the entire common
early-init suffix or its thread-library callback setup.

| Case | Observed boundary |
| --- | --- |
| 198 | Real early cache and late lock; cached names and aliases; zero, `INT_MIN`, `INT_MAX` and negative unknown names; two workers repeatedly resolve 96 shared uncommon keys, preserve each canonical pointer and join exactly |
| 199 | Worker lookup before late lock publication rejects before touching common cache/hash state; main only joins and exact-domain kernel abort is observed |
| 200 | Repeated late initialization retains the original lock, cache pointers, allocator tables and backing, without another lock construction |
| 201 | Injected read/write lock-constructor `ENOMEM` retains the complete cache/hash prefix and unchanged unprepared wrapper through one bounded report and domain abort |

The terminal fixtures compare actual allocator function/info tables, C backing
count, retained cached/uncached strings, lock creation/destruction counts and
the borrowed lock wrapper where present. No C finalizer executes. Injection is
a constructor submission rejection, not an actual mapping failure. The native
attempt fence remains installed; none of these failures permits retry.

Success retains the complete permanent cache/hash/lock graph for runtime
lifetime. Workers use distinct argument/result storage and registered event
gates; main releases gates and ends each borrow only after its exact join.
Native thread/event drain precedes normal C exit and disposal of retained plain
backing through the existing C owner list. The errno lock is not explicitly
destroyed. Zero remaining C blocks supplies no TSD retirement, physical backing
release, managed grace-period or graceful runtime-halt proof. C18 records the
same containing-owner qualification; no new cleanup family is introduced.

Full-width startup queries construct the uncommon-name hash before workers
start. The test qualifies concurrent insertion/growth and stable strings; it
does not independently qualify concurrent first construction of that hash or
every duplicate-insertion race schedule.

## Signed minimum correction and source checks

The original common formatter computed `-tval` in the signed input type before
converting to an unsigned result. For `INT_MIN`, this is undefined and the
native build sign-extended the overflowing narrow result into the wider word.
The native branch now converts to the unsigned result width before subtraction.
The same rule handles `long`, `long long`, promoted short/char and both direct
signed-word helpers without signed negation overflow. The patch retains the
original branches outside `ERTS_KNYTOS`.

The [host checker](../../../ports/erts/check-format-limits.py) compiles the
actual common formatter under C11, `-O2 -Wall -Werror`, UBSan and fatal sanitizer
recovery policy. It uses the actual configured integer-size header and asserts
that host sizes match it. Seven modes compare signed minima, neighboring
values, maxima, signs and padding to independent libc strings. A separate
unmodified pinned-source control must fail with the signed-negation diagnostic.
This is a focused arithmetic check, not a host emulator or complete formatting
qualification. See its [result](../../plans/evidence/erts-errno/format-limits-result.json).

Common errno and formatter sources also compile whole under native GNU23 /
`-Wall -Werror`; the actual guest fixture passes C11 / `-Wextra -Werror`.
Preprocessing away native branches preserves nonnative init, allocator, errno
and formatter source. The async provider remains byte-identical to OTP 29.1.2.
Source pins remain OTP `d199a49a01a2079afb6f2c5c9ae047cd4555e68d` and picolibc
`2ae376c6cdf4fef90ca2388ecf7a07457fa63cff` (1.8.12).

The [unwrapped consumer](../../plans/evidence/erts-errno/consumer.c) retains
actual early/late errno init, lookup, allocator bootstrap and SSPA constructor.
Seven omission controls reject removal of native adapter, async globals, errno,
common init, hash, native pre-init or CPU provider with expected missing
symbols. ELF checks permit no unresolved strong imports; only optional weak
`getentropy` remains. See [configure](../../plans/evidence/erts-errno/configure-result.json),
[qualification](../../plans/evidence/erts-errno/errno-result.json),
[internal-library provenance](../../plans/evidence/erts-errno/internal-result.json)
and [commands](../../plans/evidence/erts-errno/commands.json).

The retained [next-prefix consumer](../../plans/evidence/erts-errno/io-frontier.c)
still rejects missing actual `erts_init_check_io`; no stub closes that boundary.
I/O initialization, managed progress, scheduler creation, complete term
formatting, clock refresh and coordinated halt remain separate work. CPU
discovery still reports unsupported, with the reviewed one-scheduler
configuration selected explicitly. The existing signed `time=call` authority
and five-second clock sample-age policy are unchanged.

## Separate development captures

The [first filtered run](../../plans/evidence/erts-errno/failed-unknown-name-result.json)
failed its unknown-name assertion before worker execution. The
[diagnostic repeat](../../plans/evidence/erts-errno/failed-diagnostic-result.json)
preserves the exact guest mismatch above. Both raw serial/QEMU captures and
their fixtures remain separate from passing repeats, together with the initial
configure result and pre-correction patch. Neither observation deadline was
extended. The diagnostic repeat changed only fixture reporting while retaining
the original immutable export; its embedded export input map therefore still
names the earlier fixture hash. Its exact compiled fixture is retained beside
the capture.

An optimized standalone host probe printed the correct number despite the
undefined operation; its [sanitized run](../../plans/evidence/erts-errno/format-probe-ubsan.txt)
reported `negation of -2147483648 cannot be represented in type 'int'` at the
actual common source. Host output alone did not explain the guest failure;
the explicit guest diagnostic established the wider sign-extension result.
The corrected fresh export passed the focused four-case run before the full
unfiltered campaign. Failed captures are not relabeled as passing.

The [first unfiltered campaign](../../plans/evidence/erts-errno/failed-poll-exit-observation-result.json)
passed all four new cases, then failed the harness's `remaining_blocks=0`
assertion for existing `c-erts-poll-handoff` after 49 recorded passes. The final
raw serial capture contains that domain's successful marker and complete
`exit=0 released_blocks=1 remaining_blocks=0` line. The completion predicate
accepted an exit **prefix**, and `splitlines()` retained an unfinished final
fragment. Controlled chunk-boundary tests reproduce acceptance of that prefix
before the statistics arrive; a partial ASID can also satisfy the former abort
regex. The exact transient snapshot at the assertion was not retained, so
attribution of this run to a split serial record is an inference supported by
the source and controlled reproduction.

Serial observation now discards the unfinished last record before identifying
the source or evaluating terminal evidence. Complete records with bad heap
counts still fail the existing assertions. Four host regression tests cover
every exit-line split, the unsafe previous predicate, partial abort identity
and adjacent domains/CRLF. The original runner and full failed result, serial
and QEMU captures remain separate. The final campaign repeats all cases with
the original deadlines; no filtering, retry of an accepted guest operation or
budget relaxation is introduced.

## Logging increment in the same validation cohort

The [logging plan](../../plans/userspace-logging.md) records the architecture
review and the first implemented producer increment. Rust `log_event!` adds
checked bounded log IDs and severity to the existing console text. Both Rust
logging front ends preserve UTF-8 and mark actual truncation inside the same
256-byte limit. `observe` uses the structured form for its operational startup
announcement; it retains its existing message body. The [boot capture](../../plans/evidence/erts-errno/logging-boot.txt) observes
that record once in the common console from the rebuilt operational service.

All 73 runtime unit tests pass, including five logging tests, and workspace
formatting passes. An initial host `cargo test` inside the repository failed
with `E0152: duplicate lang item in crate core: sized`, loading both
`libcore-c3443f9269b850ea.rmeta` and `libcore-cf2f6fd4435682f7.rmeta`. Running from
outside the repository with its absolute manifest path follows the existing
host-tool convention and avoids the freestanding build-std configuration. The
original complete compiler output was not retained; the diagnostic above is
the observed excerpt. No failed host attempt is counted as passing.

This is a producer/text improvement. Generation-qualified log capture, live
subscriptions, per-domain/log-ID local storage and OTLP **Logs** export remain
planned. The existing OTLP service exports metrics only. The logging increment
changes no syscall ABI or ERTS terminal ownership and adds no logging-service
dependency to allocator startup.

## Reproduction and artifacts

Use clean pinned sources and fresh output directories without whitespace:

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal --native-early-state \
  --native-unicode --native-afit-start --native-poll-wake --native-block-alloc \
  --native-alloc-prereqs --native-terminal-exit --native-global-alloc --native-errno \
  --clock-sample-age-ms 5000 --otp-source /path/to/otp-29.1.2 \
  --picolibc-source /path/to/picolibc --output /fresh/erts-errno
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/erts-errno --smp 2 \
  --resource-policy crates/catten/src/resource_policy/deployment_campaign.rs \
  --disk-size-mib 32 --otp-source /path/to/otp-29.1.2 \
  --picolibc-source /path/to/picolibc --output /fresh/erts-errno-run
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/erts-errno-run/disk.img --output /fresh/disk-inspection.json
```

The runner builds bundled AArch64 services with
`scripts/build-knytos-services.sh`. Run host runtime tests from outside the
repository with `cargo test --manifest-path /path/to/knytos/Cargo.toml -p knytos-rt --lib`.

| Artifact | SHA-256 |
| --- | --- |
| Bootstrap/async/errno archive | `fd7102a1a75ed3197882988a62382c69f47ff27a4fe20a26bfd197aec31ac650` |
| Common allocator/init archive | `b218cef7c731e33b925898bd10bb38dabe434d0703a14eb582e43003e4d29891` |
| Reentrant internal archive | `a126f834d13462dad8f419e2e8d875346ddd4e6ed48396c4b3def1fde656a707` |
| Unwrapped consumer ELF | `2cfae063e169e751c90c63df003dd032dd1bbd1874f927bae5ea58e51f14f8fd` |
| Kernel | `857e60ab333967cb8b5ca8bf368e141c9fcb23ad5fc07467028a86de43fa2feb` |
| Boot image | `cfac255ac5ba56ee0d3cf946f969b2700e848faa210deaeae8fea002784f49a2` |
| Persisted object-store disk | `ca81704058ec33ce5d3937b646ce38dd8b12e2517242db25984363c1c13a1834` |

The manifest includes all four fixture identities, kernel and boot identities,
source provenance, unchanged campaign policy, input hashes and hashes of the
version-controlled evidence. Raw commands retain original build locations;
their required results and diagnostics are stored here.
