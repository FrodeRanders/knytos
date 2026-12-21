# Checked C lifecycle request view — 2026-12-21

Functional M5 work resumes after the documented
[timer-optimization deferral](../../plans/erlang-m5-deferred-timer-latency.md).
C now has a checked copy of the authenticated shutdown reason and absolute
deadline, a prerequisite for an orderly ERTS shutdown bridge. The native C
campaign passes **12 fixtures and three controls**, including cooperative signed
deployment retirement and a generation-2 successor. **Orderly OTP shutdown
remains unimplemented.**

## Interface and limits

`knytos_shutdown_request(&view)` synchronously borrows the existing runtime
lifecycle view and copies a 16-byte C structure: `uint32_t reason`, explicit
zero `reserved`, and `uint64_t deadline_ms`. The deadline retains the kernel
monotonic millisecond epoch; there is no conversion to a new relative budget.
Known deployment-retirement/node-shutdown reasons retain values 1/2; unknown
values remain explicit. Zero, expired and maximal deadlines are copied without
clamping. No capability, launch pointer or acknowledgement authority transfers.

Null/misaligned output returns `KNYTOS_INVALID` before reading/marking lifecycle
state. `KNYTOS_UNAVAILABLE` preserves every caller byte. Other pointer validity
is the C caller's responsibility. The existing boolean checkpoint remains a
predicate for event loops; the new copy is for consumers needing metadata.

Each call observes the current published runtime view. Equality on repeat is
qualified only while that request is unchanged. A subsequent authenticated
node-shutdown transition can change reason and shorten the deadline; a future
bridge must retain the earliest operation budget. This adapter does not add
atomic-snapshot semantics to the existing runtime publication protocol.
Concurrent updates, partial boot and native stop/drain ownership remain future
bridge obligations under the [lifecycle contract](../../reference/erts-lifecycle.md).

The C ABI remains version 1; this is an additive linked entry point, with no
kernel register/launch-format change. Existing finalizer, worker-join and
terminal acknowledgement checks remain in the native completion path.

## Functional validation

All **26 C ABI host tests** pass, including four new groups covering exact layout,
invalid destination before observation, complete absence preservation and
repeated reason/deadline copies across known/unknown reasons and boundary values.
C++17 header syntax and layout checks pass. Root `cargo fmt --all -- --check`,
changed Python compilation and diff-whitespace checks pass.

The native ordinary clock fixture checks null output and untouched absent output
through the exported C entry point. The opt-in `--shutdown-request` fixture
registers lifecycle CQ interest, blocks rather than polling, observes deployment
retirement, checks two equal copies and invokes ordinary C shutdown completion.
The successful request has reason 1 and deadline **26,585 ms**. Its finalizer
and zero-block terminal log precede the exact acknowledged, unforced root-1
retirement receipt for principal `0x8ce8411af6ea7677`.

Both predecessor and successor use **ASID 28**. Their lifetimes are separated
by the exact retirement fence, with deployment generations 1/2; scalar ASID
inequality is not required. The independent capture verifier checks this
ordering and rejects eight corruptions: missing request, changed deadline,
wrong reason, missing repeat/finalizer/acknowledgement, forced retirement and
wrong successor identity.

This qualifies deployment-retirement observation and the existing ordinary C
completion path. Positive node shutdown is covered only by reason conversion
in host tests, not by a native node-shutdown campaign. No ERTS application-stop,
pending-native-operation drain, cohort join or concurrent-node-transition
acceptance is claimed.

## Preserved failures and correction

Initial host test invocations encountered duplicate `core`/`sized` language
items under the repository's freestanding `build-std` configuration. The second
diagnostic log is archived; the first console-only failure was not separately
captured. Tests pass using the pinned `nightly-2026-11-14` toolchain from a
temporary working directory with an explicit workspace manifest and separate
host target directory. No repository toolchain/configuration was changed.

The initial native campaign completed ten ordinary fixtures, copied the
shutdown request twice and obtained an acknowledged, unforced retirement.
It then failed the observation deadline while the agent retried an unavailable
S3 fetch for `fixture/c-shutdown-successor`. The runner had omitted the successor
from its content-addressed disk cache. The failed run retains its exact serial,
manifest and pre-correction runner. The correction enables the established
versioned-image cache layout for this fixture and includes its successor digest.
The repeat passes with **identical signed predecessor/successor image hashes**;
application and campaign budgets were not increased. This fixture failure is
separate from the deferred timer-per-read failure and unresolved OTP rollback.

## Evidence and continuation

| Artifact | SHA-256 |
| --- | --- |
| Signed request fixture | `a0a1bc39c1db085797f8555ae65c9c3b0ec26891aa218f602759d682c5d99ed6` |
| Signed C successor | `c3bd9d48c5a6aa38d51de831041d0979db4e8adb1d9297a412e38b6467abff9d` |
| Failed campaign kernel | `da95b01a417ce5f40dd6602ec8b496685d5fad40cd470017f8acd6081f1ef4d3` |
| Passing campaign kernel | `1ff812eec12b469a74d5047a07385dd76431eba4c311b027c871a74c6eefb876` |
| Passing raw serial | `5418338547d46eb1c1adbd7378a384ce06ddb823b71670c9fe8b6cb6afa308dd` |

The [archive](evidence/2026-12-21-erts-lifecycle-request/) contains separate
failed/passing captures, fixture build manifests, host checks, exact compiled
header, final source snapshots, failed runner, verifier controls, validation
commands and a checksum ledger/replay. A final header comment clarifies later
authenticated shortening; its declarations/layout are identical to the compiled
header, whose exact bytes are retained separately. Executables, generated SDKs
and development credentials are identified rather than archived.

The next functional boundary is scheduler-safe delivery of a retained lifecycle
request to OTP init, followed by application stop and accepted-operation drain.
Final acknowledgement still requires exact native joins and complete teardown;
this copied view grants none of that authority. Full bridge tests must preserve
the original deadline through unrelated wakes and later authenticated shortening.
