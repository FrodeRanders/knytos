# Real ERTS early allocator bootstrap

Qualified 2026-11-29 on `feature/erlang-runtime`, based on `4c4458ff` plus
the inputs in the [manifest](../../plans/evidence/erts-global-alloc/summary.json).
The actual common early-init prefix now executes through `erts_alloc_init`.
It publishes real allocator dispatch tables and constructs the real scheduler
preallocator using a reviewed native headless configuration. Typed allocation,
resize and free execute on startup and a native worker. Scheduler creation,
later I/O, managed progress and coordinated runtime halt remain open.

The complete unfiltered campaign passes **123 signed fixtures and three
controls**, including all five new bootstrap cases. The successful bootstrap
domain exits with **21 released C blocks, zero remaining blocks, a 3811890-byte
heap peak and a 992-byte sampled startup stack**. The last measurement is a
sample, not a stack bound. See the [guest result](../../plans/evidence/erts-global-alloc/guest-result.json)
and [serial capture](../../plans/evidence/erts-global-alloc/serial.txt).

Read-only [disk inspection](../../plans/evidence/erts-global-alloc/disk-inspection.json)
verifies all **150 payloads**, disjoint allocations and the exact reachable
bitmap on the explicit **32 MiB** disk, leaving **9512 free blocks**. The reviewed
128-slot deployment campaign profile, two CPUs and original 180-second boot /
60-second case observation deadlines remain in effect. Default deployment
capacity is still 64 and default disk capacity 16 MiB. This does not add
persistent I/O interruption/recovery qualification.

## Real prefix and reviewed configuration

`--native-global-alloc` requires the preceding `--native-terminal-exit` chain.
The native `erts_knytos_bootstrap_allocators()` entry owns private mutable
argument slots containing static strings. It invokes the actual common prefix:
argument capture, term initialization, CPU pre-early initialization, native
thread/clock pre-initialization, thread-progress pre-initialization, crash-dump
key and process pre-initialization, original option parsing, early scheduling
storage and global allocator initialization.

The common parsers select one normal, one dirty CPU and one dirty I/O scheduler
in configuration, with zero async workers. No such scheduler thread or async
pool is started. All enabled allocator-utility profiles are local and
thread-safe, with thread-specific instances, tags and pools disabled. Fixed
allocation is disabled, initial carriers are 64 KiB and the upstream parsers
choose the actual supported strategy for each allocator. Whole unchanged
`erl_async.c` supplies real configuration storage; section collection removes
its unentered worker-pool implementation. No scheduler record, dispatch table,
provider global or term printer is synthesized.

Native CPU discovery still reports `-ENOTSUP`; the common parser's fallback and
explicit options select the reviewed configuration. The public native
initializer returns `void` and completes normally after setup; it does not
reinterpret the internal CPU metadata result as a setup status. The native
post-parse async clamp honors `ERTS_MIN_NO_OF_ASYNC_THREADS == 0`; nonnative
behavior retains its original minimum of one.

Real clock pre-initialization requires the existing signed `time=call` grant,
now present only on these additional bootstrap fixtures. The existing scoped
RPC owner supplies the sample, and its age policy remains **5000 ms**. This
short bootstrap execution does not qualify continuous refresh ownership. The
native C launch context carries no environment: explicit host lookup returns
absence without changing output storage, rejects null arguments and does not
import the build host's environment.

Common term-printer installation is deferred because its distribution, port,
reference and code-state providers belong to later startup. Existing primitive
formatting and unsupported-conversion behavior remain in effect. The original
native `early_init` wrapper explicitly rejects continuation after this prefix;
the prefix return cannot silently claim complete emulator startup.

## Admission, ownership and execution

Startup identity is checked before reading mutable phase state. The internal
boundary validates at most 32 argument slots and strings shorter than 128 bytes
before common argument copying. A terminal attempt fence prevents replay.
`erts_alloc_init` independently checks startup identity, the active prefix,
first attempt and scheduler configuration before registration or table changes.
After actual argument parsing, unsupported allocator profiles reject before
utility/table publication. The adapter profile is private and initialization
finishes before any caller launches a worker.

The real initializer installs all allocator functions and constructs the
scheduler preallocator. Runtime checks inspect actual allocator state:
thread-safe, no thread-specific instances, tags, fixed state, carrier-pool
utilization limit or delayed deallocation. The fixture delegates real provider
calls while observing constructors and injecting selected failures. The
separate unwrapped link consumer retains the same real entry points.

| Case | Observed boundary |
| --- | --- |
| 193 | Real bootstrap and typed dispatch; startup 1024-byte payload; 1 MiB block survives injected resize failure, then successfully grows to 2 MiB; worker allocates 128 bytes, grows to 4096 and frees; exact join precedes main payload release and native thread/event drain |
| 194 | Repeated bootstrap rejects before changing tables, key count, preallocator count, payload or backing |
| 195 | Worker bootstrap rejects before changing those same witnesses; main only joins, and kernel abort of the worker's exact address space is observed |
| 196 | Injected allocator-key `EAGAIN` retains the complete earlier prefix without table mutation or preallocator construction |
| 197 | Injected first-carrier allocation failure retains the partial constructor, prepared mutex, tables, registrations and backing through terminal abort |

The four terminal cases observe exactly one bounded diagnostic attempt, no
carrier release and no C finalizer. The first-carrier witness allows exactly
one `calls.sys_alloc` increment after the failed provider returns: the actual
common allocation helper increments that metric before the fatal boundary.
Every other byte of the captured constructor state remains unchanged. The
fault injections are provider submission failures, not actual mapping failures.

The complete bootstrap graph has runtime lifetime. Successful typed blocks are
freed before normal C exit; after exact worker drain, the existing owned C
allocation list disposes retained plain backing. Terminal failures retain the
complete phase-correct prefix through domain abort, without rollback, cleanup
on the failing stack or retry. This does not execute global allocator stop,
retire TSD keys, prove physical backing retirement, exercise SSPA allocation or
remote free, or establish a managed progress grace period. Only the real SSPA
constructor executes. No initialized managed runtime or graceful ERTS halt is
claimed. The existing C18 cleanup family records this qualification.

## Source and link checks

The [configure result](../../plans/evidence/erts-global-alloc/configure-result.json)
records OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d` and picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`. Common `erl_init.c` and
`erl_alloc.c` preserve the pin's nonnative source after preprocessing away
native branches and normalizing whitespace. Async source is byte-identical to
the pin. Whole common modules compile under GNU23 / `-Wall -Werror`; native
adapter and actual fixture also pass C11 / `-Wextra -Werror`. Unused-parameter
suppression is scoped to pinned upstream headers in native source and fixture.

The [unwrapped consumer](../../plans/evidence/erts-global-alloc/consumer.c)
retains bootstrap, common prefix, global initializer and SSPA constructor.
Five omission controls reject removal of the native adapter, async globals,
common init, native pre-init and CPU provider, each with its expected missing
symbol. ELF validation finds no unresolved strong imports; only the existing
optional weak `getentropy` probe remains. See the [qualification result](../../plans/evidence/erts-global-alloc/global-alloc-result.json),
[commands](../../plans/evidence/erts-global-alloc/commands.json) and
[retained symbols](../../plans/evidence/erts-global-alloc/retained-symbols.txt).
Python compilation, workspace formatting and whitespace checks pass.

| Artifact | SHA-256 |
| --- | --- |
| Native bootstrap/async archive | `479a77c8403a298e5d877787b8a56eb69a985daf460586ffb328cbd6f88ac20b` |
| Common allocator/init archive | `865d4efa48f2102c9673969e829c4d7d9d20860544a13fb3f29008e4ee8ffa9f` |
| Unwrapped consumer ELF | `d9a38a431a3515b2cf31456b07146fe19f7bc2902afd731a6a6aa4225fe04c75` |
| Kernel | `60bbfa40ae87e4291d9db68f909c63adc3b0b6893ee88381c6faa507fe1d1702` |
| Boot image | `8915d8666df107697c5326e4af9cc06b84ec92477fbde9c56742f5685d7a00a5` |
| Persisted object-store disk | `21426e4c764a862eeb300a689ef53d3cf836034ba080595f1b60d2ddcb92f511` |

The manifest includes all five fixture ELF identities, input hashes, source
provenance, unchanged campaign policy and hashes of the version-controlled
evidence. Absolute paths in raw commands identify original build locations;
the results and diagnostics needed to assess qualification are retained here.

## Separate development failures

Four filtered development runs failed before the final fresh export and full
passing campaign. Their raw results and serial/QEMU captures remain separate:

| Capture | Observation and correction |
| --- | --- |
| [Missing time grant](../../plans/evidence/erts-global-alloc/failed-no-time-grant-result.json) | Signed descriptor had zero grants. Real clock initialization failed before allocator setup. Added required `time=call`; no clock-age or deadline relaxation |
| [Async clamp](../../plans/evidence/erts-global-alloc/failed-async-clamp-result.json) | With one grant, common post-parse code clamped explicit `-A0` to one, triggering the reviewed-profile guard. Native clamp now honors the already declared zero minimum; nonnative source remains preserved |
| [CPU-result assertion](../../plans/evidence/erts-global-alloc/failed-cpu-result-assertion-result.json) | Real setup completed, but the fixture incorrectly treated internal CPU discovery's `-ENOTSUP` as setup failure. Public adapter now returns `void`; actual published configuration is checked |
| [Counter witness](../../plans/evidence/erts-global-alloc/failed-counter-witness-result.json) | Cases 193–196 passed. Case 197's byte witness omitted the common post-return failed-call metric increment. Corrected the witness to permit that exact increment while retaining all ownership checks |

The no-grant signed descriptor is retained. Its saved runner is a reconstruction
by reversing the later two-line grant addition; the original failure traceback
can display changed source text because the runner was edited after that guest
had failed. Raw guest failure and deadline observations are unchanged. The
async-clamp source and patch, CPU-assertion fixture and counter-witness fixture
are retained beside their captures.

Earlier compilation/link inventories retain nine unused late helper errors,
the full-term formatter's real provider frontier and a fixture's accidental use
of a private allocator macro. The exploratory prefix source is a probe, not
the qualified common source. The original private-macro failed fixture was not
retained; its compiler diagnostic is available. The final source guards only
the native suffix, defers the formatter and inspects the public allocator
field. No failed run is relabeled as passing.

## Reproduction

Use clean pinned source trees and a fresh output directory without whitespace:

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal --native-early-state \
  --native-unicode --native-afit-start --native-poll-wake --native-block-alloc \
  --native-alloc-prereqs --native-terminal-exit --native-global-alloc \
  --clock-sample-age-ms 5000 --otp-source /path/to/otp-29.1.2 \
  --picolibc-source /path/to/picolibc --output /fresh/erts-global-alloc
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/erts-global-alloc --smp 2 \
  --resource-policy crates/catten/src/resource_policy/deployment_campaign.rs \
  --disk-size-mib 32 --otp-source /path/to/otp-29.1.2 \
  --picolibc-source /path/to/picolibc --output /fresh/erts-global-alloc-run
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/erts-global-alloc-run/disk.img --output /fresh/disk-inspection.json
```

The runner builds bundled AArch64 services with
`scripts/build-knytos-services.sh`. No case filter or default-capacity change is
part of the accepted campaign.
