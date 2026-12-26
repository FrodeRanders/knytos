# ERTS platform prerequisites

The port targets OTP 29.1.2 at
`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. The
[programme plan](../../docs/plans/erlang-runtime-port.md#12-milestone-m5--official-erts-port)
tracks the remaining threading, allocator, I/O and bootstrap work.

The bounded [timer latency diagnostic](../../docs/reference/erts-boot-probe.md#bounded-timer-latency-diagnostics)
uses a separate fixture and the service-only `--clock-diagnostics` build option.
It records worker receive-wait distributions and refresh-query durations under
the original deadlines; timeout analysis requires explicit `--allow-timeout`
and retains the failed campaign outcome.
Optional `--wait-diagnostics` adds bounded short-event argument/duration samples;
the native runner's `--erts-wait-trace` captures kernel stages after the workload
verdict. See the same reference for coverage, perturbation and analysis commands.
The optional `--erts-qemu-timer-trace` runner profile adds bounded host timer/GIC
logging and conditional clock-domain correlation; it retains failed outcomes.
The separate `--erts-qemu-expiry-trace` source-build profile records explicit
poll/callback epochs. Its [qualification](../../docs/reports/investigations/2026-12-20-erts-qemu-expiry.md)
places most observed callback delay at the poll boundary while preserving the
original deadline failures.

The [optional Darwin main-loop build](qemu-probe/README.md#darwin-main-loop-wait)
uses a single Mach one-shot for short QEMU waits alongside the original GLib
descriptors. The [native comparison](../../docs/reports/investigations/2026-12-26-erts-darwin-poll.md)
retains the original 20-second timer-per-read budget. Use
`check-clock-refresh-service.py --timer-per-read` for the archived fixture
and the default checker for the current batched workload.

## OTP application stop probe

The [native stop probe](../../docs/reference/erts-lifecycle.md#application-stop-probe)
exercises an idle signed replacement with a two-second grace period. It
requires the packaged `stop_service` fixture. Follow the
[build and replay recipe](../../docs/reports/milestones/2026-12-22-erts-otp-stop.md).
That control still requires forced retirement. The separate two-scheduler
`--join-probe` checks the exact fixture bytes, joins all six workers and
requires acknowledged, unforced replacement. See the [join recipe and limits](../../docs/reports/milestones/2026-12-22-erts-native-join.md).

Use `--busy-join-probe` with the exact `busy_stop_service` package to exercise
both normal schedulers and cancellation of an outstanding pollset timer.
See the [busy shutdown recipe](../../docs/reports/milestones/2026-12-22-erts-busy-stop.md).

Use `--partial-boot-probe` with the exact `partial_stop_service` package to
request replacement during `start/2`. This [terminal control](../../docs/reports/milestones/2026-12-22-erts-partial-stop.md)
requires a domain abort without service readiness or cleanup acknowledgement.

Use `--stalled-stop-probe` with the exact `stalled_stop_service` package to
hold `prep_stop/1` after readiness. The [forced retirement test](../../docs/reports/milestones/2026-12-23-erts-stalled-stop.md)
requires a forced receipt without acknowledgement before successor launch.

For a signed whole-node shutdown, pass `--erts-node-shutdown` to
`ports/libc/run-tests.py` with `--erts-boot-probe-only` and one ready service.
The [idle and busy images](../../docs/reports/milestones/2026-12-23-erts-node-stop.md)
must join their workers. Add `--erts-short-node-phase` with either image to
check [exact deadline inheritance](../../docs/reports/milestones/2026-12-23-erts-node-deadline.md).
The [stalled image](../../docs/reports/milestones/2026-12-23-erts-node-stalled.md)
must undergo forced retirement while the agent shuts down cooperatively.
Each test ends with guest power-off and deploys no successor.

Use `--overlap-stop-probe` with `stop_service` compiled with `-DOVERLAP_STOP`
and run with `--erts-node-shutdown` to test [node shutdown during signed replacement](../../docs/reports/milestones/2026-12-23-erts-overlap-stop.md).
The runner submits a successor first and requires its launch to be suppressed.
By default the node deadline is earlier. Add `--erts-retain-deadline` to
the runner to [test an earlier replacement deadline](../../docs/reports/milestones/2026-12-23-erts-retain-deadline.md)
with the same image.

Use `--rpc-stop-probe` with the ordinary two-scheduler `stop_service`
package to [cancel a held native call during replacement](../../docs/reports/milestones/2026-12-23-erts-rpc-stop.md).
The runner deploys the signed hold service and waits for acceptance of a
moved payload before requesting replacement. Add `--erts-late-reply` to the
runner to have a [signed successor](../../docs/reports/milestones/2026-12-23-erts-late-reply.md)
request a late reply and verify the same server still answers a fresh call.

Use `--rpc-node-probe` with the same idle package and pass
`--erts-node-shutdown` to the runner to [drain the client and server together](../../docs/reports/milestones/2026-12-23-erts-rpc-node.md).
The runner checks both retirement receipts and distinguishes local
cancellation from the server dropping its reply token.
Select `--rpc-client-node-probe` instead to require local client cancellation
while the server retains its token through a bounded fixture pause. The server
must then reject the late reply before its own cooperative retirement; see the
[lifecycle contract](../../docs/reference/erts-lifecycle.md#node-shutdown-with-an-accepted-call).

## Experimental BEAM boot

`build-boot-probe.py` builds an isolated official interpreter executable from
the qualified native export. It loads authenticated upstream `erlang` and
`knytos_boot_probe`, starts the actual ERTS cohort and prints
`{knytos_beam_boot,500500}` before explicit domain abort. The
[execution contract](../../docs/reference/erts-boot-probe.md) gives the build/run
commands and remaining M5 gates. The default component export does not apply
this experimental patch. Full OTP application startup and orderly VM teardown
remain open.

Select `--workload messages` to execute the signed Erlang process/message and
timer workload. It checks 1,000 payload round trips, selective receive, timed
delivery/cancellation and a fixed receive deadline amid unrelated messages.
See the [message/timer results](../../docs/reports/milestones/2026-12-04-erts-message-timers.md).

Select `--workload code` to start the actual OTP code server from the embedded
init script and load two modules through public `code:load_file/1` and
`code:load_binary/3`. The primitive loader has an explicit read-only image
backend whose bytes are covered by the signed capsule. Filesystem loading,
module purge and full kernel startup remain open. See the
[code-server results](../../docs/reports/milestones/2026-12-05-erts-code-server.md).

Select `--workload io` to route OTP standard I/O to native structured logs:
stdout is INFO `erts.stdout`, stderr is ERROR `erts.stderr`, and input/terminal
requests reject. It uses actual OTP I/O formatting and supervised output loops,
with bounded UTF-8 record framing. This supplies no interactive console, file
sink or network log export. See the
[headless I/O results](../../docs/reports/milestones/2026-12-05-erts-log-io.md).

Select `--workload file` to run actual OTP file services over a signed read-only
release image. Public reads, binary/text/raw handles, seek/pread, metadata,
owner cleanup and provider loss execute without a Unix descriptor namespace.
Writable storage and full kernel integration remain open. See the
[file-image results](../../docs/reports/milestones/2026-12-05-erts-file-image.md).

Select `--workload kernel` with the dedicated
[ERTS kernel policy](../../crates/catten/src/resource_policy/erts_kernel.rs) to
boot the actual minimal kernel application, code/file services, native output
bridges and logger supervision/proxy together. It refreshes the C runtime while
retaining the qualified SDK's public header and C bridge, and uses the supported
extended heap. Full release boot and general failure/shutdown cleanup remain open.
See the [kernel results](../../docs/reports/milestones/2026-12-05-erts-kernel-boot.md).

Select `--workload release` with the same policy for actual kernel + stdlib and
an image-loaded supervised application. The normal controller parses signed
`.app` resources and the upstream error handler autoloads the two demo modules.
Two application cycles, 200 calls, stop callbacks, timer cancellation and
unload/reload execute; missing dependencies/resources reject. This remains a
fixed experimental example with deliberate terminal abort, not a general release
packager or persistent-service lifecycle. See the
[manual chapter](../../docs/manual-v2/chapters/23-erlang-applications.tex) and
[release results](../../docs/reports/milestones/2026-12-05-erts-release-application.md).

Select `--workload service --application-dir EBIN` to package a supported
precompiled application as a service that stays running. The tool captures and
validates one `.app` plus its exact BEAM module set per directory. Repeat
`--dependency-dir EBIN` for every custom dependency: up to eight applications
share the 48-file/900-KiB bundle bound. Missing/cyclic/unused dependencies and
cross-application module/registered-name collisions reject. Every application
declares kernel/stdlib. The active root exports its callback; dependencies may
omit `mod` or use `{mod,[]}` for a library with no registered names. Host
validation checks metadata and exports without executing module code.
It boots through the native image loader in dependency order and monitors init
and every application master. Qualification replaces the live service through a signed
zero-grace deployment and requires its exact forced-retirement receipt before a
C successor. This is separate from the still-unimplemented cooperative VM stop.
See the [counter example](examples/counter/src/counter_service.erl),
[dependent client](examples/counter-client/src/counter_client.erl),
[manual](../../docs/manual-v2/chapters/23-erlang-applications.tex) and
[packaging results](../../docs/reports/milestones/2026-12-05-erts-service-package.md)
and [dependency-bundle results](../../docs/reports/milestones/2026-12-06-erts-service-dependencies.md).
The [library client](examples/library-client/src/library_client.erl) and
[library resource](examples/value-library/src/value_library.app.src) demonstrate
a dependency that starts without an application master and autoloads on first use.
See the [library results](../../docs/reports/milestones/2026-12-06-erts-library-dependencies.md).

Service startup now reads a standard OTP-generated, signed-image `.boot` file through normal
init acquisition/decoding and checks its script ID/name before readiness.
`service_boot_image` identifies the exact boot bytes and source; no ambient
filesystem or injected-script fallback is used. This retains the minimal kernel
profile. Pinned unmodified `systools_make`/`systools_lib` generate the retained
`.rel`, `.script` and `.boot`; arbitrary external rebar releases are not imported.
The builder keeps `beam-boot.debug.elf` and links a stripped deployment image,
requiring identical PT_LOAD metadata/bytes and the existing 4-MiB admission limit.
Experimental
`--boot-image-control missing` or `malformed` builds deliberately failing service
images for qualification. See the
[boot-file results](../../docs/reports/milestones/2026-12-06-erts-image-boot.md).
See the [standard-script results](../../docs/reports/milestones/2026-12-06-erts-systools-boot.md).

Service startup now also publishes the six upstream managed system processes:
code purger, literal collector, three dirty-signal handlers and trace cleaner.
It shares their startup body with `erl_start` and retains upstream flags,
priorities and process references. No additional native participant is needed.
The [on-load workload](tests/load_service.erl) checks held/successful callbacks,
two completed rejected loads and callback-local cleanup through the real code
server/purger. The [verifier](tests/check-load-service.py) correlates native and
managed PIDs. See the
[system-process results](../../docs/reports/milestones/2026-12-06-erts-system-processes.md).

The service first process now enters upstream `erl_init:start/2` and initializes
the signed static `zlib`, `erl_tracer` and `prim_buffer` NIFs before `init:boot/1`.
Registered `init` is the actual first system process and `erts_init_process_id`;
a separate linked observer validates startup and monitors critical processes.
The original startup deadline spans image preparation and the observer handshake.
Native/managed PID correlation is required by the service runner. The Unix
file-NIF step is replaced by the existing signed-image
provider; socket NIFs remain absent. External NIF loading returns unsupported
before the dynamic loader. The [builtin workload](tests/builtin_service.erl)
and [verifier](tests/check-builtin-service.py) check bounded resource operations,
compression and 32 process-local cleanups. See the
[init-root results](../../docs/reports/milestones/2026-12-06-erts-init-root.md).

The signed [upgrade workload](tests/upgrade_service.erl) now exercises two live
code generations, rejection of a third atomic load, soft-purge refusal while
old code executes, eight state-preserving process migrations and final unload.
Three versions are compiled and embedded by
[`build-upgrade-input.py`](tests/build-upgrade-input.py); this supplies no external
update transport or signature verifier. Retained literal values and four exact
worker/native-cleanup correlations are checked. See the
[qualification recipe](../../docs/reference/erts-boot-probe.md#two-code-generations-and-soft-purge)
and [results](../../docs/reports/milestones/2026-12-06-erts-code-generations.md).

Service builds now refresh the published UTC sample through the existing native
poller, outside ERTS locks and managed thread-progress participation. The
five-second sample limit stays intact; a 1250-ms refresh policy also caps idle
poll waits. No native participant is added. Prepared-sample publication admission
has a four-attempt bound; query errors remain terminal. The blocking query may
delay poll dispatch for its existing one-second budget. See the
[contract and limits](../../docs/reference/erts-boot-probe.md#periodic-utc-sample-refresh)
and [results](../../docs/reports/milestones/2026-12-06-erts-clock-refresh.md).

The native OTP logger handler now preserves event severity and defaults to ID
`erts.otp`. Configure `config => #{log_id => <<"myapp.orders">>}` per handler,
with normal OTP domain filters, for independent diagnostic namespaces alongside
an aggregate. Stdout/stderr retain their compatibility routes. All records keep
the kernel's ASID/LP context and common console output; file/network sinks and
retained capture remain open. See [native event routing](../../docs/reference/erts-boot-probe.md#native-otp-event-routing).

Service builds accept `--normal-schedulers 2` for the bounded two-normal-scheduler
profile; one remains the default. The native normal schedulers use LP1 and LP0,
with seven participants inside the existing eight-slot capacity. This is separate
from the signed deployment thread limit and from Erlang process count. Raising
the native capacity needs coordinated queue/storage/bitmap changes, not only a
manifest value. See [two normal schedulers](../../docs/reference/erts-boot-probe.md#two-normal-schedulers).

Four normal schedulers are not supported yet: they would need nine participants
with the current helper cohort, exceeding the eight-slot bound. Four host/guest
logical processors do not enable that profile automatically. The
[optional expansion work](../../docs/plans/erlang-m5-worker-capacity.md#optional-expansion-beyond-two-normal-schedulers)
is recorded for future demand and does not add an M5 acceptance requirement.
Its preferred design derives node configuration from hardware, then selects
each VM's initial admitted resource profile. It does not require resizing a
running BEAM VM; the checklist includes heap, stacks, arrays, queues and node
count/byte budgets.

The [ETS workload](tests/ets_service.erl), packaged as an ordinary service,
qualifies shared sets/counters, private-table cleanup, heir inheritance and an
explicit ownership round trip. Compile it with `-DKNYTOS_ERTS_NATIVE` for the
native LP observations, and use [its checker](tests/check-ets-service.py) with
the run result and matching `--build-manifest`. The stock OTP reference uses
the same source without the definition. See the
[shared ETS contract](../../docs/reference/erts-boot-probe.md#shared-ets-and-managed-table-ownership)
and [results](../../docs/reports/milestones/2026-12-06-erts-shared-ets.md).

## Configure probe

`configure.py` exports the pinned OTP source into a new directory, adapts
target tuple recognition and runs its configure script against the
Knytos worker-libc SDK. See the [configure results](../../docs/reports/milestones/2026-11-26-erts-target-configure.md)
for the original arguments and pthread-library rejection. The default probe
retains that behavior. The explicit native probe now passes the thread gate
and stops at OTP's wall-clock-source requirement:

```sh
python3 ports/erts/configure.py --native-ethread \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/native-configure
```

This mode builds and checks the native archive, stages the selected OTP
headers and adds `--with-knytos-ethread=../sdk --without-termcap` to configure.
Headless execution uses OTP's supported termcap opt-out. It regenerates
configure from the patched pinned sources with host Autoconf and records
that version and generated-script hash. No cached POSIX feature answers
are supplied.

`knytos-ethread.m4` uses real target size checks and compile-links all 327
retained public/native API references. The captured ELF passes the C SDK's
static AArch64 layout checks. Omitting the native archive must fail linkage,
and selecting pthreads alongside Knytos must fail compilation. Configure
reports native atomics only after the selected headers enforce lock-free
widths and the actual link succeeds; native spinlock optimization is absent.

The versioned native configure patch also routes the ethread Make source
list to the nine native sources. GNU Make checks that branch and preserves
the original pthread list. Compiling the staged sources with the qualified
SDK reproduces the same native archive. These checks do not build the full
OTP Make graph or produce an emulator: thread-only configure exits 1 with
`No wall clock source found` before generating its final outputs. This
configure SDK uses the worker-libc profile, which reports realtime unavailable.
The [service-worker C profile](../libc/README.md#authorized-realtime-queries)
can query UTC through a signed time grant. The standalone clock prerequisites
below provide local getters. The explicit clock mode described next selects
their configure interface. Native-platform mode below additionally selects the
common-header path and clock sources; full ERTS startup remains open.
The [native configure qualification](../../docs/reports/milestones/2026-11-27-erts-native-configure.md)
records the retained references, two rejection controls, Make source checks
and byte-identical staged archive. Its
[evidence manifest](../../docs/plans/evidence/erts-native-configure/summary.json)
preserves the default thread gate, initial curses stop and final clock gate.

### Native clock configure selection

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --clock-sample-age-ms 5000 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/clock-configure
```

Use a fresh output directory. This opt-in mode requires native ethread and an
explicit sample age of 1..2147483647 milliseconds. It builds the service-worker
C SDK and the three-member clock archive, then adds
`--with-knytos-clock=../sdk --with-knytos-clock-max-age-ms=5000` to configure.
The chosen age is a finite qualification window; no refresh producer is
installed. Startup still requires a signed `time=call` grant.

`knytos-clock.m4` compile-links twelve retained clock/startup/performance-counter
interfaces against the actual pinned time-record contract and checks the
SDK's policy and service-worker profile. This selects native clock definitions
without successful POSIX clock, corrected-time or CPU-accounting answers.
Archive omission, signature/policy/profile mismatches and invalid native
target/backend/age/POSIX choices reject. The probe supplies `-Os` to satisfy
OTP's explicit optimization requirement, consistent with adapter builds.

Configure exits zero and emits its headers and Makefiles. Generated definitions
and native ethread source selection are checked. This does not qualify the
full Make graph: common `sys.h` still selects `erl_unix_sys.h`, the emulator
Makefile still selects Unix sources including `sys_time.o`, and the probe's
relative SDK paths still need propagation through the actual build layout.
Native platform source/header routing, startup/refresh ownership and a matching
host bootstrap remain integration work. See the
[qualification](../../docs/reports/milestones/2026-11-28-erts-clock-configure.md).

### Native platform header and clock Make routing

```sh
python3 ports/erts/configure.py --native-ethread --native-clock --native-platform \
  --clock-sample-age-ms 5000 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/native-platform
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build target/erts/native-platform --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/native-platform-validation
```

This additional opt-in selects `ERTS_KNYTOS`, `ERLANG_OSTYPE=knytos` and
`OPSYS=knytos`. Common upstream `sys.h` includes `erl_knytos_sys.h`, which
provides standard C prerequisites, the existing native clocks and a scalar
remaining-duration record. It imports no Unix sys header or descriptor/signal
backend. Unsupported native operations retain upstream declarations without
success stubs. Conflicting platforms, a missing service-worker profile,
the extracted-record probe and descriptor-readiness requests reject.

The generated emulator Makefile selects the three clock objects instead of
Unix platform objects. The qualifier stages generated configuration into OTP's
in-tree layout and builds those objects with the actual Make rules. SDK paths
are absolute in this mode so the compiler works from the emulator directory.
GNU libc declaration visibility exposes implemented routines such as `memrchr`;
it does not supply feature-test answers or implement POSIX services.

Clock-only qualification uses OTP's `ERTS_SKIP_DEPEND=true` and marks the
unneeded BEAM generator and Git-version include as old through Make's `-o`.
It creates no substitute generated headers. The full dependency/generation
graph remains unqualified. Only the logging template's default verbosity is
rendered outside ERTS configure. Unix and Win32 source lists are preserved.

The linked consumer includes complete pinned `sys.h`, `erl_threads.h`, native
`ethread.h` and generated configuration, with dependency checks excluding the
Unix and extracted time-record paths. It checks all fourteen time-record
fields and twelve clock interfaces. The guest campaign uses this Make-built
archive and complete headers for startup/worker reads and terminal controls.
OTP's configured stack-protector flags are retained; the campaign checks the
Picolibc constructor initialized its guard, without claiming secret entropy.
See the [qualification](../../docs/reports/milestones/2026-11-28-erts-platform-routing.md).

Native ERTS startup, refresh ownership, I/O, CPU accounting, whole-emulator
dependencies and matching host bootstrap remain open. The optional mode below
covers generated emulator metadata. The sample
window is still finite and installs no refresh producer. This is not an
emulator boot or a complete platform implementation.

### Generated emulator metadata

Add `--native-metadata` to the native-platform configure command to build the
pinned host YCF source generator and run the actual complete `GENERATED`
target before compiling clocks:

```sh
python3 ports/erts/configure.py --native-ethread --native-clock --native-platform \
  --native-metadata --clock-sample-age-ms 5000 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/native-metadata
```

The host tool uses the exported pinned OTP sources and their upstream
standalone Makefile. Build/test inputs are checked against pinned Git blob
identities before compilation. The host test environment selects this export's
wrapper and executable ahead of installed tools. The upstream YCF test suite
must pass. This is a pinned source generator, not a complete host Erlang
bootstrap or a compiler for preloaded BEAM modules.

The native Make dependency for each YCF transform is that actual host
executable. Other platforms retain the target-library dependency. Interpreter
opcode generation explicitly uses full-width code pointers (`large`) instead
of an unexpanded code-model placeholder; this does not enable JIT or change
the native compiler's code model. Upstream Perl/YCF rules generate opcode,
atom, BIF, allocator, version, driver and yielding-C metadata, including the
real `GENERATED` marker. This mode builds clocks without marking that target
old. Whole-emulator dependency scanning and the optional Git-version include
remain outside this bounded qualification.

Unchanged upstream `erl_term.c` and `erl_init.c` compile using these generated
headers. The native profile permits upstream's `+A0` lower bound; this creates
no async pool and does not qualify positive pool sizes. The preflight retains
the common time-supervisor's remaining CPU-accounting/calendar diagnostics
rather than inventing those implementations. Missing metadata, changed host source and missing generator
controls reject. See the [qualification](../../docs/reports/milestones/2026-11-28-erts-generated-metadata.md).

### Native UTC calendar and common time supervisor

Add `--native-time` after `--native-metadata` to compile the common time
supervisor and BIF source with native calendar routing:

```sh
python3 ports/erts/configure.py --native-ethread --native-clock --native-platform \
  --native-metadata --native-time --clock-sample-age-ms 5000 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/native-time
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build target/erts/native-time --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/native-time-validation
```

This headless profile defines local calendar time as UTC, with no DST or
ambient `TZ` policy. The four current-date/time getters read the published
authorized clock and use reentrant `gmtime_r`; no RPC occurs in a getter.
Preparation failure leaves the output unchanged. Statusless upstream getters
diagnose and abort when the clock is unavailable, stale or out of range.
Validated local/universal conversions preserve their fields under UTC;
the pure upstream Gregorian conversions remain common code.

`statistics(runtime)` raises `notsup`: existing scheduler counters do not
provide a generation-preserving domain total with the required user/kernel
accounting. The unused CPU reader, declaration and mutex are excluded.
The test-only `proc_sig_block` hook also raises `notsup` until a native blocking
contract exists. Other platforms retain their original branches.

The generated Make rules build a fourth clock object for the calendar adapter.
Whole common time-supervisor and BIF compilation must pass. A separate archive
of the actual common time-supervisor object lets signed C fixtures execute its
calendar functions using section GC. This qualifies the selected calendar
surface; it does not execute the entire time supervisor or an Erlang BIF.
The [qualification](../../docs/reports/milestones/2026-11-28-erts-time-supervisor.md)
records host error tests, native Gregorian/current-clock tests and signed
denial/terminal controls. Full ERTS startup, continuous refresh, CPU accounting,
timer integration and emulator boot remain open.

### Native platform pre-initialization

Add `--native-pre-init` to the native-time configure command to build the
actual `erts_sys_pre_init` entry point. Run the resulting directory with the
same `--erts-time-init --erts-platform-build ... --smp 2` guest command above.
The campaign automatically adds early-startup success and terminal controls.

Pre-init calls native `ethr_init`, then unchanged common
`erts_init_sys_time_sup`. The latter consumes `sys_init_time`'s prepared native
record and installs common clock metadata. This profile is startup-only,
one-shot, headless and unbound. It installs no Unix signal/affinity inheritance
callbacks. Lock instrumentation and signal-function profiles reject at compile
time until their initialization contracts are ported.

Native ethread still owns its identity/event registrations. Worker creation
rejects until separate late initialization has committed the startup event.
Repeated/worker calls and preparation failures terminate through the qualified
ethread diagnostic. Missing clock authority after thread commit terminates the
partial startup domain; the committed prefix cannot be retried. The generated
Make rules build a separate pre-init archive alongside the four clock objects.
Actual common-code linkage must pass; archive omission and unsupported-profile
controls must reject.

See the [qualification](../../docs/reports/milestones/2026-11-28-erts-pre-init.md)
for common-initializer execution, late/worker handoff, exact join, final local
owner release and terminal controls. This does not execute common emulator
`early_init`, the later correction/timer initializer or a complete ERTS startup.
CPU topology, stack/capacity qualification, remaining platform hooks, continuous
refresh, I/O and the host bootstrap remain open.

### Internal libraries and common CPU pre-initialization

Add `--native-internal` to the native-pre-init configure command, then run the
same signed guest command with the resulting platform-build directory. This
mode stages the generated internal-library Makefile and builds the actual
regular and reentrant three-member archives: `erl_printf_format.o`,
`erl_printf.o` and `erl_misc_utils.o`. Their C sources and the common
`erl_cpu_topology.c` source must match the pinned Git blobs exactly.

Native target-specific function/data sections let section GC discard unused
utilities from those objects. The common CPU pre-early object also builds
through emulator Make rules. The selected prefix must link without replacement
ERTS symbols; without later native modes, selecting the `select`-based sleep helper or
descriptor stream formatter still rejects. The existing optional weak Picolibc
`getentropy` hook remains;
its absence uses the already-qualified non-secret stack-guard fallback.

CPU counts, quota, topology and affinity have no native discovery provider yet.
The upstream getters report unsupported information; this is distinct from
the initial one-scheduler policy. Signed fixtures exercise real CPU-info
allocation/update/destruction, common CPU pre-early initialization followed by
native thread/clock pre-init, buffer formatting through both archive variants
and exact worker joins. Test-only linker wrapping injects malloc rejection while
successful allocations use the real C allocator. Failed common preparation
stops before native pre-init. A successful common CPU-info object remains for
the domain lifetime and is released by C runtime exit after worker drain.

The [qualification](../../docs/reports/milestones/2026-11-28-erts-internal-cpu.md)
records actual execution and artifact identities. Later CPU topology/allocator
initialization and its lock, discovery/binding, common emulator `early_init`
and full boot remain unqualified. Full startup also needs a terminal policy
for rejected CPU-info allocation before invoking the later initializer, which
requires a nonnull object. Sleep, descriptor stream formatting, remaining
platform hooks, capacity, continuous refresh and matching host bootstrap remain
open.

### Fixed console streams and terminal CPU preparation

Add `--native-console` to native-internal mode. Its source-preservation controls
also require `unifdef` on the build host. Run the same signed guest command
with the resulting platform-build directory.

Native common stream helpers use the existing C runtime's fixed stdout/stderr
and recursive locks. Default printf/fprintf and va_list forms retain the lock
through a whole formatted call, including native `erts_vprintf`. Character
and bulk output use actual `fputc`/`fwrite`; there is no descriptor backend or
retry of a short output prefix. Unsupported FILE objects reject before locking,
and oversized callback spans reject before I/O. CRLF conversion still reports
the logical input length. Descriptor formatting remains unported. Sleep fails
linkage unless the additional native-sleep mode below is selected.

Native CPU pre-early initialization now requires fresh startup state. It
prepares the CPU-info object before publishing outputs or its runtime owner.
Allocation failure, reentry and worker invocation emit a bounded diagnostic
and abort, including when diagnostic output fails. A worker rejects before
reading startup's mutable CPU-info pointer. Successful CPU ownership remains
unchanged: the runtime keeps it through worker drain and normal C exit.

The [qualification](../../docs/reports/milestones/2026-11-28-erts-console-startup.md)
records both archive variants, recursive/cross-thread stream locking, exact
records and CRLF bytes, output faults, untouched preparation outputs and
terminal controls. Nonnative source is preserved by native-macro removal and
comparison against the pinned source, retaining string-literal whitespace.
The formatter and CPU source identities are now patched native identities;
the other two internal C sources still match the pin in console-only mode. Full emulator startup,
CPU discovery, descriptor I/O, stack/capacity and continuous refresh remain open.

### Native millisecond sleep

Add `--native-sleep` after native console selection and run the same signed
guest command. Generated Make rules build the real common `erts_milli_sleep`
in both internal archives. Its native branch calls the staged
`knytos_erts_sleep.h`; removing `ERTS_KNYTOS` preserves the pinned nonnative
source. Earlier modes retain their unsupported-POSIX-sleep link control.

Nonpositive durations return zero without clock reads or waits. A positive
duration prepares one checked unsigned monotonic deadline. It waits on the
registered participant's private CQ through `knytos_thread_wait`, rounds
fractional milliseconds upward and caps individual waits at `UINT32_MAX`
milliseconds. Ready and deadline results are hints: it rereads the local clock
and retains the original deadline across every wake and long-delay chunk.
It creates no event, completion capability or heap allocation and does not
consume the reactor's CQ zero.

Clock failure/reversal, unrepresentable deadlines, waiter rejection, shutdown
and unexpected wait statuses diagnose and abort the domain, including when
diagnostic output fails. Returning a retryable-looking result would let existing
ERTS callers loop over rejected waits. This initial native policy returns zero
only after a valid delay or a nonpositive no-op; it provides no recoverable
interruption result. No formatter, finalizers or local resource teardown enter
the failure path.

The host boundary checker uses the same staged helper under UBSan with an
independent clock/wait source. Signed fixtures call the actual common function
from both archives on startup and a worker, deliberately send unrelated private
CQ wakes, join the exact worker and destroy their fixture event. Link-only
wrappers inject terminal errors; production libraries contain no fault hooks.
See the [step and acceptance criteria](../../docs/plans/erlang-m5-native-sleep.md).
The [qualification](../../docs/reports/milestones/2026-11-28-erts-native-sleep.md)
passes the full 41-case combined guest campaign and three controls, plus fifteen
host boundary/fault cases, without changing production deadlines or disk size.

This is a timer delay, not resource readiness or continuous clock refresh. A
reactor using it delays its own application work. IRQ/signal contexts, arbitrary
enclosing locks, full-emulator call sites and complete startup remain unqualified.

### Native system allocator

Add `--native-sys-alloc` after native sleep selection. The explicit
`ERTS_KNYTOS_SYS_ALLOC` marker propagates through configure and generated Make
flags. Native Make selects `erts_sys_alloc.o` and builds the actual common
`erl_alloc.o` and `erl_alloc_util.o`. The native archive exports the seven system
allocation entry points declared by the real `erl_alloc.h`; it uses the existing
Rust-owned C heap and creates no second allocator or capability registry.

Ordinary allocation/reallocation/free retain the C ABI contract, including
freeable zero-size allocation, null release, original preservation on failed
nonzero resize and consuming nonnull zero-size resize. Initialization is a
no-op because the C entry point already initialized that heap. Type/context
arguments retain the upstream system allocator's unused semantics.

Aligned allocation requires a nonzero power of two and an admissible byte
count. It calls the native aligned-byte primitive directly; C11
`aligned_alloc` keeps its separate size-multiple rule. Invalid alignment returns
null with `EINVAL`; overflow or allocation failure returns null with `ENOMEM`.
The C heap accounts the exact requested bytes. Large alignments retain one
Rust-owned data allocation and separate fallibly prepared metadata, avoiding an
alignment-sized retained prefix. Publication follows both preparations;
metadata failure drops the unexposed data owner. Release detaches the exact
owner before data/metadata destruction outside the C-list guard.

Aligned resize allocates first, copies the smaller logical size and frees the
original only on success. Failure leaves that original live. A zero-size aligned
replacement remains a freeable allocation. Release uses the retained layout
rather than reconstructing an owner from the caller's alignment scalar.
Ordinary C pointer/size validity applies; freeing C bytes does not prove physical
heap-frame retirement. Frozen historical SDK capsules retain their recorded
allocator binding; the native kernel profile refreshes the runtime and system
allocator explicitly.

This real aligned backend enables the common allocator's 16 KiB native carrier
layout and header-offset checks. The only common source adjustment marks a
captured input used only by the unavailable mseg branch; native-macro removal
preserves nonnative source. Common `erl_alloc.c` matches the pin exactly without
the optional native fatal-allocation mode described below.
Compilation does not establish full allocator startup or carrier migration.

The signed fixtures exercise both allocation families on startup and a registered
C SDK worker, inject preparation failures, check exact logical prefixes after
grow/shrink, test invalid/overflow/zero/null requests and release all local bytes
after exact join. A separate fixture leaves one ordinary and one aligned block
for normal C exit, requiring two releases and zero remaining blocks. Fault
wrappers exist only at the fixture link boundary. See the
[step and acceptance criteria](../../docs/plans/erlang-m5-system-allocator.md).
The [qualification](../../docs/reports/milestones/2026-11-28-erts-system-allocator.md)
passes strict compilation of all three objects and the complete 43-case signed
campaign plus three controls. Earlier compile failures are retained separately.

There is no mmap/mseg support, cache retry, new memory capability or added
physical-release authority. Full ERTS allocator initialization, integrated
pressure, actual mapping failure, enclosing ERTS locks/IRQ contexts and complete
emulator boot remain unqualified.

### Common early runtime state

Add `--native-early-state` after native allocator fatal handling. Generated
upstream Make builds actual `erl_term.o`, `erl_thr_progress.o` and
`erl_process.o`. Retained consumers link common term initialization, progress
pre-init, process pre-init and their default TSD getters against the real native
ethread backend and common thread-fatal handler. `erl_term.c` stays
byte-identical; native-macro removal preserves nonnative progress/process code.

Both mutable initializers permit one startup commit and reject workers before
reading startup-owned state. Each prepares its sole fallible TSD registration
in a local value before changing common state. The remaining common writes are
infallible, ending in its commit flag. Repeated/worker calls and preparation
failure terminate through bounded common thread-fatal reporting, including when
the diagnostic fails. Existing registrations remain live; no failed prefix is
replayed or cleaned up on the failing stack.

The [step and acceptance criteria](../../docs/plans/erlang-m5-early-state.md)
cover ordered common initialization, distinct keys, NULL default data, actual
current/later comparisons on startup and a real worker, exact join and seven
terminal rejection cases. The initial global progress value stays unchanged.
No managed participant is registered; a future value supplies no grace-period
or reclamation proof. Fixture thread-event cleanup leaves zero C heap blocks
while common TSD registrations remain runtime-lifetime metadata. The fixture
borrows those keys without deleting or adopting them.

Full thread-progress initialization, participant registration, deferred
reclamation, scheduler/process creation, full allocator startup and emulator
boot remain separate. This adds no capability owner or runtime ABI.
The 69-fixture cohort retains more desired deployments than the default
64-slot registry admits. Select the reviewed 128-slot
`crates/catten/src/resource_policy/deployment_campaign.rs` through the C
runner's `--resource-policy` option. This preserves scoped owners until
retirement and inherits every other resource default.
The [qualification](../../docs/reports/milestones/2026-11-28-erts-early-state.md)
passes all 69 signed fixtures and three controls with that explicit profile,
preserving the earlier default-capacity failure separately. Final inspection
verifies 96 payloads and the exact bitmap on the unchanged 16 MiB disk.

### Common Unicode prerequisite

Add `--native-unicode` after early state. Generated upstream Make builds the
whole pinned `erl_unicode.c` unchanged. Strict compilation and retained
consumers qualify `erts_analyze_utf8`, `erts_analyze_utf8_x` and
`erts_make_list_from_utf8_buf` without replacement VM providers. An omission
control rejects all three consumers; the linked ELF retains no strong imports.

The [step](../../docs/plans/erlang-m5-unicode.md) checks every Unicode scalar,
prohibited surrogate encodings, malformed and partial input, exact consumed
prefixes, Latin-1 classification, atom-length limits and resumable scan budgets
on startup and a real worker. The list constructor receives only valid,
nonempty analyzed input and sufficient caller-owned words. Terms and the worker
argument remain borrowed through their last observation and exact join; no
process heap or atom table is manufactured. These pure helpers require no
Unicode initializer. Unicode BIFs, normalization, filename conversion, atom-table
initialization and complete allocator/emulator startup remain separate work.
The [qualification](../../docs/reports/milestones/2026-11-29-erts-unicode.md)
passes 70 signed fixtures and three controls with the reviewed 128-slot campaign
profile. All 97 payloads and the exact bitmap verify on the unchanged 16 MiB
disk. The earlier source-checkout failure remains separate.

### Adaptive-fit constructor startup

Add `--native-afit-start` after Unicode. Generated upstream Make builds actual
adaptive-fit/first-fit, atom, hash, index and global-literal dependency objects.
The qualification archive also retains the real common allocator utility,
thread-fatal and allocator objects. Strict builds preserve nonnative source;
atom/hash/global-literal sources remain byte-identical. Retained consumers and
six omission controls establish the selected constructor's real linkage.

The native generic constructor validates its pointers/alignment and scans at
most 249 prefix bytes to establish a maximum length of 248. The fixed atom-name
buffer has 255 bytes and its longest suffix uses seven, without a copied NUL.
This bound precedes common instance mutation, mutex preparation and carrier
creation. Lazy name-atom construction repeats the same check before copying.
The caller retains stable name storage through its last lazy use; the fixture
uses static names and fresh static instances. Strategy-specific private field
preparation precedes entry into the generic constructor.

Native alignment, migration, main-carrier and uninitialized info-atom failures
use bounded common thread-fatal reporting. The linked index-capacity error also
uses that terminal boundary. Main-carrier rejection retains its prepared mutex
and every prior owner until domain abort, including failed diagnostics, without
failing-stack destruction. Ordinary absent-prefix rejection returns before
instance resource preparation.

The [step](../../docs/plans/erlang-m5-afit-start.md) exercises empty/short/exact-fit
names on startup and a real worker. Each instance creates its mutex and aligned
64 KiB main carrier using actual default callbacks, publishes a free block and
keeps its carrier/metadata live through exact join. Normal C-runtime exit drains
workers then releases the retained plain C backing; this is separate from common
allocator stop or physical retirement. Failure injection covers the constructor's
mutex/carrier preparation boundaries, rather than a real mapping failure.

The expanded campaign selects `--disk-size-mib 32` explicitly. The C runner and
image producer keep their 16 MiB defaults; `--size-mib` selects the image
producer's explicit size, and both reject values outside 16--1024 MiB before
creating output. The existing reviewed 128-slot deployment profile accommodates
all desired fixtures. Whole allocator initialization, allocation/resize/free,
common stop, pooling/migration, atom/global-literal initialization and full
emulator boot remain open. First-fit construction and index-capacity rejection
are linked dependencies outside this step's runtime execution coverage.
The constructor-only mode retains that stop-link gate. Native poll-wake mode
below supplies interrupt ownership and qualifies the bounded local stop path.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-afit-start.md)
passes all 81 signed fixtures and three controls. All 108 payloads and the exact
bitmap verify on the explicit 32 MiB disk, leaving 28775 free blocks. The earlier
source-preservation and fixture-build failures remain separate.

### Native poll wake and local stop

Add `--native-poll-wake` after adaptive-fit startup. Generated upstream Make
selects `erts_poll_wake.o` as a native platform object. It implements the
upstream `erts_check_io_interrupt` interface with one real native event holder,
including the upstream NULL-thread behavior. The header's caller-owned holder
owns its event, with Rust retaining C backing and the waiter's private CQ.
Initialize zeroed storage once, never copy a live holder, retain it through every
producer/waiter call and close with exclusive lifetime access after joins.
Rejected preparation leaves it empty; `EBUSY` from close preserves it.

The native wait uses the existing registered event source and one monotonic
deadline. Interrupts latch until reset and are hints, rather than driver I/O
completion. Reset and recheck the actual resource before waiting. Indefinite
waits require an arranged producer and terminal path. `WANT_NONBLOCKING` still
rejects: descriptor/driver readiness, poll-thread association and the complete
common check-I/O loop are separate work.

The [step](../../docs/plans/erlang-m5-poll-wake.md) retains actual common
scheduler-poke and allocator-stop consumers. Runtime coverage calls the common
poke helper with a caller-owned sleep-info argument carrying the real native
wake holder; it does not register a scheduler or progress participant. It checks
latching, clear, timeout rounding, one budget across unrelated CQ hints,
cross-worker publication, exact join and local stop on startup and a worker.
Preparation, close, signal/reset and wait faults retain the owner through their
explicit error or terminal path.

Native common stop is qualified for unused, externally quiescent, local
adaptive-fit instances with default system callbacks. It rejects stopped,
pooled/deferred/fixed/thread-specific/custom-callback state before release and
checks every allocator's live-block counters. The mutex is destroyed while all
carriers remain owned: busy rejection preserves the complete prefix. The
following known local release suffix retires the carriers, clears the main
carrier pointer and keeps the stopped fence. Callers must end all block and
metadata borrows first; these guards do not provide concurrency exclusion.
Normal C-runtime exit retains the global utility mutex until worker drain.
Pooled/deferred cleanup, full I/O and emulator boot remain open. Local block
allocation is qualified by the following mode.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-poll-wake.md)
passes all 94 signed fixtures and three controls. All 121 payloads and the exact
bitmap verify on the explicit 32 MiB disk, leaving 23611 free blocks. The full
check-I/O and standard poll-thread association link gates remain explicit.

### Common local block allocation

Add `--native-block-alloc` after native poll wake. Generated upstream Make
builds whole common `erl_nif.c`, `erl_time_sup.c` and `time.c` plus native
`erts_assert.o`. The NIF and timer-wheel sources remain byte-identical to the
pin. The native vector header now includes `stddef.h` itself, so `erl_nif.h`
can precede `sys.h`. A retained, unwrapped consumer links actual
`erts_alcu_alloc_ts`, `erts_alcu_realloc_ts`, `erts_alcu_free_ts` and
`erl_assert_error`; each new provider has an omission control.

The native OS assertion boundary delegates to the bounded ethread diagnostic
and domain abort. The common time supervisor's two checked monotonic-regression
branches retain full signed 64-bit previous/current values through one bounded
native write and abort, including failed output. They preserve complete owners
and do not enter uninitialized emulator shutdown. Nonnative behavior remains
preserved.

The [step](../../docs/plans/erlang-m5-block-alloc.md) executes real local
thread-safe adaptive-fit instances using the nonfixed standard allocation type,
no tags, no pool and default system callbacks. The caller owns stable instance
and name storage, retains all blocks through their last use and keeps the entire
allocator/block borrow through exact worker join. Free all blocks and end all
metadata borrows before local stop. The stopped instance cannot be reused.
Thread safety serializes block operations; it does not synchronize destruction.

Coverage includes zero/NULL and overflow behavior, fragmentation/reuse, extra
multiblock carriers, single-block growth/shrink, both carrier transitions,
failed preparation/resize with the original block usable, worker resize and
local stop. Actual live MBC and SBC payloads reject premature stop without
mutation/release. Startup and worker assertions retain the same complete owner.
The monotonic helper tests exercise full-width diagnostics and failed output;
they do not force a clock reversal in an initialized supervisor.

No global allocator dispatch table, scheduler, NIF instance or time provider
is synthesized. Real NIF/time modules close the retained link dependencies;
fixture entry guards require those uninitialized providers to remain unused
in the tags-off/fixed-off profile. Full `erts_alloc_init`, typed/fixed/tagged
allocators, managed progress, NIF/time startup, pools, continuous refresh and
complete emulator boot remain open. Local C backing disposal supplies no
physical-retirement or arbitrary enclosing lock/IRQ proof.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-block-alloc.md)
passes all 102 signed fixtures and three controls. All 129 payloads and the exact
bitmap verify on the explicit 32 MiB disk, leaving 20246 free blocks. The retained
global-init consumer with only this mode rejects twelve dependencies, including best/good-fit
constructors, timer sizing, scheduler-specific preallocation and emulator
shutdown providers.

### Additional allocator prerequisites

Add `--native-alloc-prereqs` after local block allocation. Generated upstream
Make builds whole common `erl_bestfit_alloc.c`, `erl_goodfit_alloc.c`,
`erl_hl_timer.c` and `erl_sched_spec_pre_alloc.c`. Their actual constructors
and size query close six more global-init dependencies; no substitute provider
or global dispatch table is installed. The retained global-init consumer now
rejects six legacy shutdown/MSACC/code-index dependencies with this prefix alone;
the following native terminal-exit mode closes that link boundary.

The [step](../../docs/plans/erlang-m5-alloc-prereqs.md) executes ordinary
best-fit, address-ordered best-fit and good-fit through the same real common
block APIs, with default system callbacks and tags/fixed/pool state disabled.
Stable caller-owned instances and payloads stay borrowed through worker resize
and exact join. Free all blocks and end all metadata borrows before local stop.
Normal exit retains only the utility mutex through worker drain.

Native local stop also accepts these best/good-fit instances. Good-fit must
retain its exact private creation/destruction callback pair; native validation
checks those identities before any mutation or mutex destruction. The known
callback only updates private auxiliary-carrier pointers after list changes;
it neither allocates nor waits. Custom callbacks, busy mutexes and actual live
payloads reject with the complete prefix retained through domain abort. These
checks do not replace external lifetime exclusion. Never reuse a stopped
instance or inspect its stale private strategy roots.

Premature best/good-fit atom formatting and invalid timer sizing use one bounded
native fatal report and abort, including failed output. The three actual timer
size queries execute on startup and a worker without allocating. This supplies
no initialized timer service, scheduled timer, grace period or physical-release
authority. The real scheduler preallocator constructor is linked only: execution
still requires actual global dispatch/progress startup. NIF/common-time state,
pools, full I/O and complete emulator boot remain open.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-alloc-prereqs.md)
passes all 111 signed fixtures and three controls. All 138 payloads and the exact
bitmap verify on the explicit 32 MiB disk, leaving 15990 free blocks. Both new
success domains stop all three allocators before C exit and leave zero C blocks.

### Native terminal exit

Add `--native-terminal-exit` after allocator prerequisites. Actual common
`erts_exit` and `erts_flush_exit` route to one bounded native report and
whole-domain abort while retaining their complete containing owners. The report
preserves the requested exit code, flush flag and initialization marker. Zero
status, flush requests and initialized markers all use this terminal policy;
it supplies no successful flush, crash dump, graceful halt or C finalization.
An orphan `erts_exit_epilogue` rejects through bounded native fatal reporting.

The formatter uses private stack storage, with a 160-byte format-scan bound,
48-byte string fields and a complete write of at most 240 bytes. It supports
`%s`, `%d`, `%u` and `%%`, preserving full-width `int`/`unsigned` values and
sanitizing control characters. Unsupported or incomplete conversions stop with
an explicit marker before reading an unknown argument type. No stdio,
allocation, common term formatting or shared formatter state is entered.
Failed output still aborts. Earlier caller output, such as upstream usage text,
is outside this report's bound.

The [step](../../docs/plans/erlang-m5-terminal-exit.md) retains actual exit
entry points and the global allocator initializer. Its consumer no longer
requires the six legacy shutdown/MSACC/code-index providers, and none of those
names is supplied by a dummy definition. At this stage the initializer is
linked only; the following bootstrap stage qualifies its execution with real
startup configuration, early state and containing owners.

Runtime fixtures retain a real block, main carrier and held allocator mutex
through the report and abort. The worker borrows the complete owner while main
only joins; exact-domain kernel abort is observed. An injected initialized
marker checks terminal policy without constructing scheduler/NIF state.
Concurrent exit arbitration, reentrant console/IRQ contexts, coordinated halt
and physical retirement remain separate qualification gates.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-terminal-exit.md)
passes all 118 signed fixtures and three controls. All 145 payloads and the exact
bitmap verify on the explicit 32 MiB disk, leaving 13218 free blocks. The initial
missing-header Make failure remains separate from the passing fresh export.

### Global allocator bootstrap

Add `--native-global-alloc` after terminal exit. The native adapter's
`erts_knytos_bootstrap_allocators` supplies a reviewed private argument array to
the actual common early-init prefix. That prefix now executes real CPU, term,
thread/clock, progress and process pre-initialization, parses scheduling options,
initializes early scheduling storage and calls `erts_alloc_init`. The actual
common initializer installs its own allocator tables and scheduler preallocator;
no substitute table, scheduler record or provider global is used.

The [step](../../docs/plans/erlang-m5-global-alloc.md) selects one normal,
one dirty CPU and one dirty I/O scheduler in configuration, with zero async
workers. It uses local thread-safe allocators, disabled fixed/tagged/pool/
thread-specific profiles and 64 KiB initial carriers. These counts configure
future scheduling; no scheduler or async thread is started. Native parsing
honors the platform's declared zero-async minimum. Whole `erl_async.c`
provides the real configuration storage without initializing its worker pool.
The later native early-init continuation still rejects explicitly.

Startup identity is checked before mutable phase state. Bounded private
arguments precede common copying and a terminal attempt fence prevents replay.
The allocator itself requires that active prefix and rejects repeat/worker
entry before registration or table mutation. Parsed profile validation precedes
utility/table publication. Every partial prefix and original C backing owner is
retained through a terminal failure, without rollback or retry.

The bootstrap requires the signed `time=call` grant for real clock
pre-initialization. It retains the existing five-second sample-age policy.
The public native entry returns normally only after allocator setup; it does
not expose the CPU discovery value as a status code. Native CPU discovery still
reports `-ENOTSUP`, with the common parser selecting the reviewed configuration.

Explicit host lookup now reads the validated original launch environment
through the [configuration adapter](../../docs/reference/application-environment.md),
including before common allocator initialization. Missing keys preserve outputs. Common
term-printer installation is deferred until its distribution/port/code state is
available; the existing unsupported conversion and terminal diagnostic policies
remain in effect. No replacement printer is installed.

Typed allocation, resize and free use the real global dispatch on startup and
a worker. Exact join ends the worker's complete argument/block borrow before
release. The complete bootstrap graph has runtime lifetime; after worker drain,
normal C exit disposes its retained plain backing through the existing owned
allocation list. Zero C heap blocks do not prove TSD retirement or physical
release. No managed runtime, timer service, I/O backend, pool/grace period or
coordinated shutdown is initialized by this profile.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-global-alloc.md)
passes all 123 signed fixtures and three controls, plus five host link-omission
controls. All 150 payloads and the exact bitmap verify on the explicit 32 MiB
disk, leaving 9512 free blocks. The four development failures remain separate
from the fresh passing export and unfiltered campaign.

### Common errno lookup

Add `--native-errno` after global allocator bootstrap. The actual common prefix
then calls `erts_errno_init` after allocator publication, building the permanent
error-name cache with real typed allocation. Whole `erl_errno_str.c` supplies
cached names, aliases and stable strings for uncommon signed integer values;
the real common hash module supplies construction, insertion and growth. No
replacement table or pre-allocator malloc fallback is used by the native path.

Native signed formatting converts to the unsigned result type before taking a
magnitude. This handles signed minima without overflow or narrow sign extension
for all supported variadic signed widths and both signed-word helpers. Seven
host limit modes compare the actual common formatter to independent strings
under UBSan; an unpatched-source control rejects signed minimum negation.
Nonnative source is preserved.

Early and late errno initialization require startup identity before mutable
phase checks. Each attempt is terminally fenced. Unprepared lookup rejects
instead of constructing an implicit native cache. Startup can use the cache
and uncommon-name hash before workers exist. After native thread late setup,
the startup caller must execute `erts_errno_late_init` before allowing worker
lookup. It prepares the real native read/write lock before release publication;
workers acquire that publication before reading any common errno state.
Repeated lock initialization rejects before replacement or mutation.

The [step](../../docs/plans/erlang-m5-errno.md) exercises cached and full-width
unknown names, shared uncommon keys on two workers, stable returned pointers
across hash growth and exact joins. The complete permanent cache/hash/lock graph
has runtime lifetime. After worker drain, normal C exit disposes its retained
plain backing; zero C blocks supplies no lock-destruction, TSD retirement or
physical-release proof. Terminal rejection and lock-constructor submission
failure retain the complete prefix through bounded reporting and domain abort,
without finalizers, cleanup or replay. Later common I/O initialization remains
an unresolved real provider boundary.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-errno.md)
passes 127 signed fixtures and three controls, seven link omissions and seven
native signed-format limit modes under UBSan with an unpatched rejection
control. Four host tests cover complete serial-record observation. All 154
payloads and the exact bitmap verify on the explicit 32 MiB disk, leaving 6301
free blocks. The signed-minimum failures and the first full run's incomplete
exit-record observation remain separate from the passing fresh repeat.

### Native I/O registry hash

Add `--native-safe-hash` after errno. Whole real `safe_hash.c` supplies the
16-lock registry primitive required by check-I/O's non-contiguous event path.
The [step](../../docs/plans/erlang-m5-safe-hash.md) qualifies caller-owned zeroed
table storage on the real global allocator. Native startup checks precede
mutable phase reads; callbacks, allocation type, retained name and initial size
validate before a terminal attempt fence. Initial sizes are 16..1024; common
rounding and rehash run normally up to 1024 bucket slots. Growth rejection
retains the accepted insertion, original graph and rehash lease through abort.

Two workers insert distinct/shared keys, trigger real rehash and preserve entry
borrows through exact joins. Statistics/enumeration and erase then run under
external quiescence. Plain-byte callbacks do not qualify resource-bearing driver
callbacks or lifetime safety of concurrent erase after lookup. Prepared locks
and the table/vector graph have runtime lifetime; C exit disposes plain backing
after worker drain. There is no generic table-stop or physical-retirement proof.
The real `erts_init_check_io` provider and native pollset/source contract remain
open. No Unix/Win32 backend or fabricated descriptor provider is selected.

The registry probe emits normal C logs with `knytos_log_event` and the
`erts.io.registry` log ID. The front end rejects malformed IDs, severity, UTF-8,
control characters and overlong input without committing its output flag.
Valid emission reports truncation while retaining the same console syscall;
file routing, log capture and network log export remain separate work.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-safe-hash.md)
passes 133 signed fixtures and three controls with the explicit 256-slot
campaign profile, eight omission controls and strict whole-source/fixture
compilation. All 160 payloads and the exact bitmap verify on the selected
32 MiB disk, leaving 1746 free blocks. Defaults remain unchanged.

### Owning native timer-source pollset

Add `--native-pollset` after the registry hash. The
[step](../../docs/plans/erlang-m5-pollset.md) qualifies a native C ABI reactor
whose first real sources are buffer-free kernel timer completions. Eight fixed
slots retain actual Rust `Completion` owners behind never-reused domain-local
tokens. Startup owns its CQ-zero lease; peer interruption borrows the object
through exact joins. Timeouts, interrupts and rejected waits preserve accepted
work. Explicit close cancels local timers before ending the lease and freeing
typed backing; an unclosed C exit fences plain heap disposal and aborts with
the complete owner retained.

This is an operation-owning prerequisite, not common `erts_poll_*`, descriptor
readiness, driver callbacks or `erts_init_check_io`. Independent CQ-zero readers
and submissions needing their own ring records must be excluded by the caller.
Source-specific IPC/socket owners, borrowed buffers, managed progress and
poll-thread association remain integration work.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-pollset.md)
passes 135 signed fixtures and three controls, nine omissions and strict
common/fixture compilation. All 162 payloads and the exact bitmap verify on
the explicitly selected 48 MiB disk, leaving 32458 free blocks. The two new
development ELFs alone would use most of the prior image's remaining headroom;
capacity was selected before the full run. Defaults and deadlines are unchanged.

### Common check-I/O initialization

Add `--native-check-io` after the native pollset. The actual common initializer
parses the private one-pollset/one-poller profile, allocates its thread/result
vectors and prepares 128 driver locks, the preallocation spinlock and the real
1024-slot registry with 16 locks. Its eight common poll APIs use the Rust-owned
timer backend and non-contiguous 64-bit source identities. See the
[step](../../docs/plans/erlang-m5-check-io.md).

Poll interest is separate from operation custody. DEL preserves accepted work;
unselected terminal results remain cached. Readiness is one-shot, and rearming
does not submit another timer. Source close requires deselection. Startup owns
the poller; peers only interrupt the actual common thread record and end their
borrows through exact joins. Terminal backend stop leaves the closed outer
wrapper alive for those common records until C exit.

Without `--native-time-core`, only no-timeout and infinite-timeout sentinels
are supported. Finite deadlines require the initialized common ERTS clock and
otherwise reject before mutation; the time-core step is described below.
Managed driver dispatch rejects before uninitialized participant/driver access.
Actual socket/IPC sources, borrowed buffers and full ERTS startup remain open.
No foreign polling backend or fabricated runtime provider is selected.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-check-io.md)
passes 142 signed fixtures and three controls, thirteen provider omissions and
strict common/native/fixture compilation. All 169 payloads and the exact bitmap
verify on the existing explicit 48 MiB disk, leaving 27320 free blocks. All
18 C ABI and 77 runtime host tests pass. Defaults and deadlines are unchanged.

### Common thread-progress and queue startup

Add `--native-progress-init` after common check-I/O. The native helper calls
actual `erts_thr_progress_init`, `erts_thr_q_init` and `erts_init_utils` on the
qualified allocator/errno and I/O graph. Four managed and two unmanaged slots
match the private early-startup profile. The real common core, callback arrays,
progress cells and wakeup storage are initialized before release/acquire
publication; the real queue element preallocator follows with its own terminal
attempt fence. See the [step](../../docs/plans/erlang-m5-progress-init.md).

Native worker/startup borrows exercise balanced unmanaged delay references,
including nesting, without advancing global progress. Participant registration
rejects before TSD, callbacks or counters change. No managed cohort, queue
operation or reclamation contract is qualified by these constructors. The
[worker capacity prerequisite](../../docs/plans/erlang-m5-worker-capacity.md)
supplies eight native participant slots for the selected six-slot ERTS profile.
Finite supervisor deadlines, CPU topology setup,
managed pollers and full VM startup remain open.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-progress-init.md)
passes 152 signed fixtures and three controls, seventeen provider omissions,
18 C ABI and 77 runtime host tests, and four serial-observation tests. All 179
stored payloads and the exact bitmap verify on the existing explicit 48 MiB
disk, leaving 19677 free blocks. Defaults and deadlines are unchanged.

### Common CPU fallback and late thread startup

Add `--native-late-startup` after progress initialization. The explicit helper
uses actual captured CPU pre-init limits and the common fallback, keeping CPU
discovery unsupported. It selects one main-thread hint, zero reader groups and
one counter group. Actual common counter setup, all three upstream ethread
allocator callback triplets, late thread initialization, errno publication and
disabled-by-default microstate early synchronization execute in order.

The [step](../../docs/plans/erlang-m5-late-startup.md) retains partial prefixes
through terminal rejection and keeps real allocator tuples behind worker/TSE
borrows through exact joins. Event preparation releases only unaccepted
temporary context/node storage; key failure retains its prepared accounting
mutex. Microstate atoms, per-thread accounting, CPU binding, managed
participants and full `erl_start` remain open. The
[capacity prerequisite](../../docs/plans/erlang-m5-worker-capacity.md) now supplies
eight native participant slots; managed cohort publication remains open.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-late-startup.md)
passes 162 signed fixtures and three controls, twenty-one provider omissions,
18 C ABI and 77 runtime host tests, and four serial-observation tests. All 189
stored payloads and the exact bitmap verify on the existing explicit 48 MiB
disk, leaving 11536 free blocks. Original failed fixture captures remain
separate; defaults, clock policy and deadlines are unchanged.

### Native system arguments and common environment

Add `--native-sys-env` after late startup. The
[step](../../docs/plans/erlang-m5-sys-env.md) supplies actual `erl_sys_args`
and synchronized global environment access over the pinned common tree.
The existing launch manifest carries a signed, bounded environment record;
the C startup adapter exposes it as `envp` before constructors, and ERTS copies
its original immutable values after late startup. The writable C copy and ERTS
mutations remain independent of the initial configuration.

Native node preparation validates entry/byte limits and allocates fallibly
before replacing an old node. Partial import/merge failures retain the complete
accepted graph through terminal abort. Workers use the real rwmutex; local and
global trees clear only after their borrows end. Traversal is unordered.
Native environment term conversions, managed participants and full VM boot
remain open. Platform completion is qualified separately below. Success uses checked INFO `erts.startup.environment`.

The [qualification](../../docs/reports/milestones/2026-11-30-erts-sys-env.md)
passes the unfiltered 174-fixture M5 campaign and three controls. All 201 stored
payloads and the exact bitmap verify on the preselected 64 MiB disk, leaving
32504 free blocks. The opt-in 256-slot campaign now admits 3072 ordinary/4096
total CQs with 6/8 MiB backing after its original queue admission rejection;
production defaults remain unchanged. The original failure, diagnostic replay
and passing fresh build are retained separately.

### Native platform completion and floating point

Add `--native-sys-init` after the environment step. The
[contract](../../docs/reference/erts-platform-startup.md) supplies actual
`erl_sys_init`, fixed-stream configuration and checked AArch64 IEEE FP state.
The native build stages pinned `sys_float.c`, changes its platform initializer
and checks scientific precision before passing an `int` to the real formatter.
The nonnative source branch remains preserved.

Startup requires completed system arguments/environment and enters once.
Readiness follows actual locked setvbuf and zero FPCR/FPSR readback. Rejection
retains the earlier graph through abort. Two workers retain distinct rounding
and status across real event waits, while startup keeps its own state. Exact
joins end payload/event borrows before clear and normal C exit. Success uses
INFO `erts.startup.platform`; independent logging sinks remain planned.
The [step](../../docs/plans/erlang-m5-sys-init.md) retains acceptance scope.
Its [qualification](../../docs/reports/milestones/2026-11-30-erts-sys-init.md)
passes 181 unfiltered fixtures and three controls, with all 208 stored payloads
and the exact bitmap verified on the existing explicit 64 MiB disk.
The fixed native early-startup integration is described below. Managed
scheduling, time supervision, driver integration and full VM/BEAM boot remain
open.

### Native capacity for the selected cohort

The [capacity prerequisite](../../docs/plans/erlang-m5-worker-capacity.md)
expands the C runtime and ethread adapter to startup plus seven workers. Eight
private completion queues cover those participants, while CQ zero remains the
reactor. The loader admits the additional four ring pages and queue bundles
through the existing image and queue accounts. Production resource limits stay
at their defaults; the extended campaign's queue capacity is described above.
`knytos_thread_slot_capacity()` reports the trusted queue-backed bound; it
reserves no kernel thread or stack admission. Synchronization byte bitmaps have
an explicit compile-time bound of eight participants.

Seven simultaneous workers execute after the real common late-startup graph.
The fixture observes all eight TSEs, broadcasts through waiter bit seven,
separate errno/TSD cells, a high-slot event wake and exact joins before reuse.
Real submission rejection and injected C-boundary join observation rejection
preserve existing owners. Accepted worker event failure rolls back unaccepted
event storage and retains the entire cohort through terminal domain abort.
Standalone thread/detached fixtures fill all seven slots as well.

The [qualification](../../docs/reports/milestones/2026-11-29-erts-worker-capacity.md)
keeps actual managed participant publication, initialized time supervision,
platform hooks, managed I/O, full VM/BEAM boot and coordinated halt open.
Its success record uses checked INFO `erts.startup.workers`; independent log
capture and sinks remain planned.
The unfiltered 166-fixture M5 campaign and 32-fixture worker-libc campaign each
pass three controls. Kernel regression completes all 17 registered deferred
tests; 95 runtime/C ABI host tests pass. All 193 persisted payloads and the
exact bitmap verify, leaving 8170 free blocks on the existing 48 MiB disk.

### Terminal allocator failures

Add `--native-alloc-fatal` after common utilities. Actual common
`erts_alc_fatal_error`, `erts_alloc_enomem`, `erts_alloc_n_enomem`,
`erts_realloc_enomem` and `erts_realloc_n_enomem` terminate through the native
bounded diagnostic and domain abort. They retain numeric error, operation, type
and full-width size without accessing allocator metadata, stdio, crash dumping,
thread progress or full emulator shutdown. Only the NOMEM vararg contract reads
a size; other failures report zero. Invalid numbers remain scalar diagnostics
instead of indexing tables that may be absent or corrupt.
Operation values `0/1/2` mean allocate/resize/free; error values `0/1/2` mean
unsupported/out of memory/missing allocator. Type numbers use the generated
`erl_alloc_types.h` map and retain its unsigned 32-bit representation.

The native common branch never frees an original resize allocation, runs C
finalizers, retries diagnostics or converts a worker failure into a successful
thread exit. Existing byte, lock and worker owners remain live until domain
abort. This is terminal retention, not local disposal or physical-retirement
proof. The existing console is still serialized and nonreentrant; IRQ/signal
handlers, arbitrary outer locks and simultaneous terminal callers remain
unqualified.

The [step and acceptance criteria](../../docs/plans/erlang-m5-allocator-fatal.md)
cover real rejected allocation/resize, exact scalar reports, invalid metadata,
a worker holding a mutex while startup holds stderr, and failed diagnostic
output. Full `erts_alloc_init`, carrier operations and normal `erts_exit` /
emulator shutdown remain separate work. Nonnative common code is preserved.
The [qualification](../../docs/reports/milestones/2026-11-28-erts-allocator-fatal.md)
passes 61 signed fixtures and three controls. All 88 final object payloads,
disjoint allocations and the exact bitmap verify on the unchanged 16 MiB disk.

### Common utilities and caller-owned terms

Add `--native-utils` after common allocator utility bootstrap. Generated
upstream Make builds the real `utils.o` and byte-identical `big.o`. Strict
compilation, native-macro removal and omission links check both actual internal
library variants. Native `SysIOVec` describes borrowed opaque bytes through
`void *` and `size_t`; independent type/layout assertions preserve the LP64
record without supplying descriptor I/O. `erts_isfinite` uses the real C SDK
classification for finite values, signed zero, subnormal, infinity and NaN.

The common `erts_print` dispatcher uses the existing console, fixed/bounded
buffer, dynamic-buffer and callback formatters. Descriptor selection rejects
before formatting with `-ENOTSUP` and `errno=ENOTSUP`; direct descriptor
formatter linkage remains unsupported. Callback failure can follow consumed
output and propagates without retry. Upstream dynamic-buffer growth failure
returns `-ENOMEM` and clears the visible string, retaining its caller's buffer
and recorded length. Neither path promises rollback of output.

Actual unsigned/signed small and big integer, cons, string and list builders
operate on a live caller-owned C allocation. Sizing queries precede allocation;
the caller must provide sufficient aligned backing, valid lengths and inputs,
retain every referenced term's backing and end all term borrows before freeing
it. These upstream internal helpers do not perform general capacity admission.
They introduce no process heap, GC, atom table or global-literal provider.
Native `sys_alloc_opt` rejects tuning with upstream's unsupported return value
zero; it cannot control the Rust-owned C heap through libc `mallopt`.
`erts_init_utils_mem` runs before worker publication; statistics remain `-1`.

The [step and acceptance criteria](../../docs/plans/erlang-m5-common-utils.md)
cover startup and actual ERTS worker execution, guarded heap backing, exact
join and zero remaining C allocations. The
[qualification](../../docs/reports/milestones/2026-11-28-erts-common-utils.md)
passes the complete 53-case signed campaign and three controls. All 80 final
object payloads and the exact reachable bitmap verify on the unchanged disk.
Full allocator/carrier operations,
tuple/global-literal and atom publication, general big-number arithmetic,
thread progress, shutdown and complete ERTS startup remain separate work.

### Common allocator utility bootstrap

Add `--native-alcu-init` after native system allocation. Generated Make builds
the real common `erl_alloc_util.o` and `erl_init.o`; the new archive links
`erts_alcu_init` and `erts_thr_fatal_error` with the actual native ethread backend.
No replacement common function or unsupported strong import is accepted.
Both source patches preserve nonnative code under native-macro removal.

The native allocator utility initializes once on startup. It rejects workers
before reading startup's mutable state, then rejects reentry, null input and
rounding overflow before mutation. It prepares the common atom-initialization
mutex before changing pool/configuration state. The remaining local common
initialization cannot fail; the final `initialized` assignment commits the
prefix. Preparation failure terminates rather than replaying or rolling back a
partially accepted initializer.

The common fatal thread handler uses the existing bounded native diagnostic
and domain abort, retaining operation and error context. This includes `ENOMEM`:
the native path does not enter full-emulator crash-dump cleanup, stdio,
`strerror`, finalizers or worker teardown. A failed diagnostic still aborts.
The existing diagnostic's ordinary-userspace, nonreentrant-console scope applies.

The common mutex stays in the existing Rust-owned C allocation list for the
runtime's lifetime. A fixture borrows it through an actual ERTS worker handoff,
joins that exact worker, disposes fixture/thread-event state and retains the
single common owner until normal C exit. The fixture does not adopt or destroy
the common mutex. Separate domains test reentry, worker calls, null/overflow
input, mutex preparation failure and failed diagnostics; another accepts the
largest representable carrier-size rounding input without allocating a carrier.
Fault wrappers exist only at the fixture link boundary. See the
[step and acceptance criteria](../../docs/plans/erlang-m5-allocator-bootstrap.md).
The [qualification](../../docs/reports/milestones/2026-11-28-erts-allocator-bootstrap.md)
passes the complete 51-case signed campaign and three controls, with strict
compilation, source-preservation and link-omission checks. Normal C exit releases
the one retained bootstrap mutex after exact worker drain.

This qualifies utility bootstrap and its retained mutex, not full
`erts_alloc_init`, atom publication, carrier allocation/migration, arbitrary
enclosing lock/IRQ/signal contexts or physical domain retirement. It adds no
capability owner, cleanup family, memory-segment backend or retry authority.

## Native monotonic clock prerequisite

`erts_monotonic.c` implements OTP's `erts_os_monotonic_time` and
`erts_sys_hrtime` as local scalar reads through `knytos_clock_monotonic_ns`.
Both return signed nanoseconds. A source error or a value beyond the signed
64-bit range terminates the domain; these OTP interfaces have no error result.
Successful reads allocate no memory, issue no RPC and perform no wait. They
rely on the kernel's counter contract without claiming frequency correction.
The diagnostic path uses a bounded literal and domain abort, and is not
qualified for IRQ, signal or reentrant console contexts.

This independent archive uses the worker-libc profile and requires no time
grant. The native-clock configure probe selects its link interface; native
platform mode also selects it through complete common `sys.h` for clock builds:

```sh
python3 ports/erts/check-clock.py --otp-source /path/to/otp29 \
  --picolibc-source /path/to/picolibc --output target/erts/clock-interface
python3 ports/libc/run-tests.py --erts-clock --smp 2 \
  --picolibc-source /path/to/picolibc --output target/erts/clock-validation
```

Use fresh output paths. `build.py --monotonic-clock` builds only
`erts_monotonic.o`; the default nine-member ethread archive remains separate.
The checker extracts the pinned LP64 types and function declarations,
compile-links both retained references, rejects signature and unit mismatches,
checks archive dependencies and exercises both functions at their numeric and
error boundaries under host undefined-behavior sanitization. The signed fixture
reads both clocks under a native mutex on the startup thread and one worker.
See the [qualification](../../docs/reports/milestones/2026-11-27-erts-monotonic-clock.md).

Full-platform system-time integration remains open. OTP reads it inside `erts_get_time_mtx` and from
scheduler BIFs. The service-worker UTC query can block for its one-second
budget and can reject grant preparation as busy, so it cannot simply replace
that statusless hot-path getter. The C ABI provides
[caller-owned samples and bounded local projection](../libc/README.md#caller-owned-utc-samples-and-local-projection).
The blocking query supplies the service's UTC/counter anchor and drift; local
projection uses one scalar counter read with an explicit sample-age limit.
The standalone system-clock prerequisite below supplies publication, explicit
refresh, step adjustment and terminal expiry. Native-clock configure selection
is available above; the service profile now integrates startup and periodic
reactor refresh, while full `erl_start` remains open.
Full-platform `sys_init_time` and paired-clock integration,
performance-counter selection and timer-wheel integration remain unqualified.

## Published system-clock prerequisite

`erts_system_time.c` implements the pinned `erts_os_system_time` and
`erts_os_times` interfaces. `knytos_erts_clock_refresh` queries a signed UTC
sample outside clock-read locks, then attempts local publication with a
caller-chosen nonzero nominal sample-age limit. `knytos_erts_clock_publish`
can publish an already prepared immutable sample. It validates representation,
age and signed range; it does not authenticate caller-provided scalars.

Two static slots retain only copied non-owning data. A reader increments a
global pin count, selects the active slot, copies its sample/limit and releases
the pin before local projection. A publisher takes one admission flag and
requires zero pins before reusing the inactive slot. New readers can use the
prior active slot while preparation proceeds, then the completed replacement.
Sequentially consistent count/index operations order retirement and publication.
The bounded roster has startup plus at most seven workers, with no reentrant
read callbacks, so the count cannot wrap. There is no allocation, RPC, native
mutex acquisition or explicit wait/retry on the read path. Native atomic
operations are lock-free; this is not a wait-free latency guarantee.

Busy publication returns `KNYTOS_BUSY` and preserves the active sample. Every
fallible query/validation step precedes slot mutation. Refresh does not retry
or extend an old anchor. The status-bearing `knytos_erts_clock_read` preserves
output on error; the statusless ERTS getter emits a bounded diagnostic and
aborts on missing time, expiry, counter error or signed-range exhaustion.
Each reader validates its captured sample even if a replacement has appeared.
Replacing the sample may step UTC in either direction; no global monotonic UTC
clamp is invented. Original uncertainty/NTP age remain metadata, not a UTC
accuracy or security guarantee. IRQ/signal/reentrant use remains unqualified.

The paired getter follows OTP's generic fallback: sequential local monotonic
and system reads. It is not an atomic single-counter pair. The archive remains
a standalone prerequisite. The startup adapter below supplies time metadata;
the service profile integrates the existing poller as its refresh producer.
Broader asynchronous refresh remains open. A runtime must arrange successful
initialization before its first
clock read and refresh before its chosen validity policy expires.

```sh
python3 ports/erts/check-system-clock.py --otp-source /path/to/otp29 \
  --picolibc-source /path/to/picolibc --output target/erts/system-clock-interface
python3 ports/libc/run-tests.py --erts-system-clock --smp 2 \
  --picolibc-source /path/to/picolibc --output target/erts/system-clock-validation
```

Use fresh output directories. `build.py --system-clock` builds the two clock
objects with the service-worker SDK. The checker compares four actual pinned
clock declarations and three scalar types, rejects return/pointer mismatches,
links the full surface and checks archive dependencies. Nine host scenarios
include deterministic reader/publisher admission, backward steps, expiry,
failed refresh, signed bounds and slot reuse after copying. A four-thread
stress scenario checks 15,000
reads against 5,000 independent publication attempts under ThreadSanitizer.
The signed profile covers live replacement during worker reads, getters under
a native mutex, explicit refresh, grant denial, cold getter domain abort and
a later survivor. See the [qualification](../../docs/reports/milestones/2026-11-27-erts-system-clock.md).

## Startup time adapter

`erts_time_init.c` supplies the pinned `sys_init_time` and
`erts_late_sys_init_time` entry points. Its status-bearing
`knytos_erts_init_time` prepares one authorized UTC sample, validates its local
projection, prepares all metadata, then publishes the sample before committing
the caller's result. Query, validation or publication errors preserve that
entire result. The statusless OTP initializer emits a bounded diagnostic and
aborts on failure. A failed diagnostic still terminates.

The metadata reports an available, uncorrected monotonic source, signed
nanosecond units, unlocked/nonextended reads and actual native function names.
Resolution fields describe initial conservative numeric granularity from the
sampled counter frequency and drift, not UTC uncertainty or refresh rate.
Full-platform refresh must also qualify its descriptive-metadata policy if
granularity changes. The generic
timer-wheel unit remains one millisecond. `erts_clock_platform.h` maps the
performance counter to local high-resolution monotonic time with nanosecond
units; it supplies no CPU-accounting ticks or CPU-time implementation.

Source inspection finds the initializer through Unix `sys_init` calling
`erts_init_sys_time_sup`, before `erts_init_time_sup` creates the time
supervisor's locks. The complete native platform path is not built yet.
`erts_late_sys_init_time` needs no counter wrap extender and performs no
refresh. It never renews the original sample's age. Runtime refresh scheduling
uses the service reactor described above; the standalone constructor probe
installs no producer. Full startup, asynchronous refresh and latency/pressure
qualification remain separate.

```sh
python3 ports/erts/check-time-init.py --otp-source /path/to/otp29 \
  --picolibc-source /path/to/picolibc --output target/erts/time-init-interface
python3 ports/libc/run-tests.py --erts-time-init --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/time-init-validation
```

Use fresh paths. `build.py --platform-clock --otp-source ...` builds three
clock objects with the service-worker SDK and an explicit probe profile. Its
default `--clock-sample-age-ms=5000` is a five-second qualification window;
the generated compiler define is mandatory and nonzero. It is not a runtime
refresh policy. `stage_time.py` extracts the actual LP64 initialization record,
initializer and declarations from pinned OTP `sys.h`. The explicit
`KNYTOS_ERTS_TIME_CONTRACT_PROBE` flag selects that slice; without it the adapter
includes the real `sys.h`. This standalone profile does not qualify the complete
sys header or select sources in OTP Make. Native-clock configure uses the same
explicit record boundary; the additional native-platform mode above compiles
complete common `sys.h` and the generated clock Make rules.

The checker verifies all fourteen scalar field types/offsets and record
size/alignment, rejects a wrong field type and missing/zero age policies,
and links the native initializer. Nine host scenarios cover metadata,
granularity arithmetic, unchanged outputs, source/publication errors and
terminal startup failure. The signed profile exercises real initialization,
immutable metadata and local counters on startup/worker threads, missing-grant
denial, startup domain abort and a later survivor. See the
[qualification](../../docs/reports/milestones/2026-11-27-erts-time-init.md).

## Standalone archive

`build.py` compiles each adapter as a separate AArch64 object and packages
them as `libknytos_ethread.a`. It prepares the pinned worker-libc SDK,
uses the same freestanding C11 profile and emits an adjacent build manifest
with archive, member and source hashes. Use a fresh output path.

```sh
python3 ports/erts/build.py --picolibc-source /path/to/picolibc \
  --output target/erts/prerequisites/libknytos_ethread.a
```

Consumers include `knytos_ethread.h` and link the archive through
`ports/libc/build.py --include ports/erts --library /path/to/libknytos_ethread.a`.
The aggregate header exposes the standalone prerequisites. An explicit
staged OTP header selection and bounded native bootstrap are described below.
ERTS CPU/runtime data, clock-source configuration and the full build remain open.

### Pinned interface check

`check-interface.py` reads declarations directly from the pinned OTP Git
objects and checks the public `ethr_*` functions exposed by the aggregate header.
It compiles those declarations alongside the adapters, checks six scalar
typedefs against OTP's target-size branches, and verifies the nine portable
records' member order, field types, offsets, size and alignment. It also
checks the double-word value union, two option enums and thirteen public
event, name and ordering constants. Opaque native event, mutex, thread and
key representations remain platform-specific.

```sh
python3 ports/erts/check-interface.py --otp-source /path/to/otp29 \
  --picolibc-source /path/to/picolibc --output target/erts/interface
```

Use a fresh output directory. The check builds the archive, generates an
AArch64 consumer with retained address references to every covered function,
and links it through the worker-libc SDK. It verifies all references and
archive members in the link map. Two compile rejection controls change a
function return type and a portable field type; each must fail with the
corresponding diagnostic.

The checker also retains references to the 33 native callable names.
Scalar native names are source-level aliases to the existing full-barrier
functions; word-pair names are shared native implementations. Their
callability is checked separately from matching the public OTP prototypes.

The initial [recorded check](../../docs/plans/evidence/erts-interface/summary.json)
matched and linked 253 functions (184 inline atomic and 69 other functions),
all nine portable records, both enums and the constants. Both mismatch
controls rejected. The [generated consumer](../../docs/plans/evidence/erts-interface/contract.c)
and [diagnostics](../../docs/plans/evidence/erts-interface/diagnostics.txt)
retain the checked declarations and negative results.

This checks declaration slices against the current standalone surface.
It does not include OTP's complete `ethread.h`, execute the consumer,
select an upstream backend or qualify unavailable functions. Full ERTS
startup remains open; the native-clock configure mode above passes the clock gate.
Runtime behavior is covered by the signed campaigns below.

### Upstream header selection

`otp-29.1.2-ethread.patch` adds explicit `ETHR_KNYTOS` branches to OTP's
own `erts/include/internal/ethread.h`. OTP still supplies its scalar types,
thread options, allocator/init layouts, thread/TSD declarations, and the
public thread-event structure and flags. The selected branches use the
adapters' non-owning native identities, C11 atomics, events and mutexes.
`ethr_native_types.h` is shared with the standalone thread and TSD headers.

The selection keeps low-level locks and thread-event operations external,
including when `ETHR_TRY_INLINE_FUNCS` is requested. This preserves the
adapters' ownership and callback checks and prevents OTP's pthread-backed
inline implementations from replacing them. Conflicting pthread/Win32
selection and a missing worker-libc profile reject at compile time.
`knytos/ethr_extensions.h` exposes the existing bounded bootstrap and drain
helpers after the selected header; these remain private Knytos interfaces.

```sh
python3 ports/erts/check-interface.py --upstream-header \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/header-interface
```

`stage_headers.py` exports pinned Git objects to the new output directory,
applies the version-controlled patch without fuzz and copies adapter headers
under `internal/knytos/`. It leaves the source checkout untouched. The
explicit compile-probe profile takes integer sizes from Clang's target
builtins and uses OTP's existing 64-byte cache-line assumption. It is not a
generated Autoconf result. The interface checker verifies the selected
include path, compiles normal, inline and debug modes, links the covered
surface and checks four rejection controls.

The signed profile compiles lock, atomic, thread-event, allocator and
memory-barrier fixtures through that selected header, including debug
thread-event and barrier fixtures. It changes their aggregate include in generated
copies and retains the original test logic. Run it in a fresh guest:

```sh
python3 ports/libc/run-tests.py --erts-header --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/header-validation
```

The [header-selection qualification](../../docs/reports/milestones/2026-11-27-erts-header-selection.md)
records the selected paths, artifacts, modes and signed results. This closes
selection for the currently qualified adapter surface. Native `ethr_init`
and `ethr_late_init` are implemented for the bounded profile below; ERTS
CPU/runtime configuration remains open. Terminal diagnostics are also below.
The double-word and data-barrier interfaces are described below. No emulator
is built by this probe. Default configure retains its pthread rejection;
thread-only configure reaches the wall-clock gate, while the explicit
native-clock probe completes configure.

## Atomic operations

`ethr_atomics.h` provides the pinned interface's 32-bit and word-sized
atomic families for the AArch64 C11 profile. Each family includes init,
set, read, exchange, compare/exchange, arithmetic and bitwise operations
with the unspecified, dependency, read, write, acquire, release and full
barrier variants. The 184 entry points include the two address accessors.
These are inline functions compiled into their consumers. The archive
supplies the accompanying thread and event adapters.

Every operation variant currently uses sequentially consistent atomic
access and full fences before and after it. This deliberately exceeds the
weaker variants' minimum ordering requirements. Exclusive initialization
uses C11 `atomic_init` between those fences. Compile-time checks require
native lock-free integer and word operations. The double-word family and
native-only atomic-library setup are described below.

Unsigned backing preserves modular arithmetic without signed overflow.
Compare/exchange returns the observed old value on either success or
failure. Bitwise read-and/read-or return the old value, while add-read,
increment-read and decrement-read return the new value. Storage remains
caller-owned and correctly aligned throughout all accesses. The borrowed
address accessor is for low-level interoperability; ordinary accesses
through it require exclusion from concurrent atomic users.

The signed fixture checks every operation/barrier combination, contended
arithmetic across four participants, and atomic publication before join.
Its publication flag has no CQ readiness source. A test-only observation
loop has a fixed load bound, one monotonic deadline and terminal failure;
production waiting still needs a concrete notification contract. The same
value matrix also runs under host undefined-behavior sanitization.
The [atomic qualification](../../docs/reports/milestones/2026-11-26-erts-atomics.md)
records the complete API inventory, signed results and concrete AArch64
publication fences.

### Double-word atomics

`ethr_dw_atomics.h`, included by the atomic header, implements init, set,
read and compare/exchange in all seven barrier forms, plus the address and
native-capability queries: thirty additional entry points. The selected
upstream header exposes the same definitions. `ethr_dw_sint_t.sint[2]`
preserves the pinned value layout and little-endian low/high word indices.

Double-word compare/exchange returns a boolean. Success preserves the
expected value; failure replaces both expected words with one coherent
observed pair. Value and expected arguments may alias one another, but
must be separate from the atomic backing and remain live throughout the
call. Bit copies preserve signed patterns without signed arithmetic.

The opaque object occupies three words (24 bytes) and requires only word
alignment (8 bytes), matching OTP's minimum base-alignment assumption.
`ethr_dw_atomic_addr` selects a 16-byte-aligned pair within those words.
The object must stay at its original address after initialization through
all users. Do not bitwise copy it to a new address. The returned address
is borrowed; ordinary word accesses require exclusion of atomic users.
Initialization also requires exclusive access.

The implementation uses 128-bit `__atomic` builtins with a `may_alias`
integer type for accesses across adjacent word objects. A compile-time
check requires native lock-free 16-byte operations; the profile supplies
no locked or `libatomic` fallback. Each operation has full fences on both
sides, even for the weaker barrier forms. Exclusive init copies the pair
between fences without reading uninitialized storage. There is no per-object
allocation or cleanup.

The qualified AArch64 compiler emits exclusive-pair loops. Read validates
its loaded pair by writing it back exclusively, so even reads require
writable backing. Native retry loops are lock-free, not wait-free; they do
not park on a CQ or acquire the blocking lock adapters. The native query
reports that qualified capability. The atomic initializer and native
introspection use the same native-only profile described below.

The [double-word qualification](../../docs/reports/milestones/2026-11-27-erts-double-word-atomics.md)
records both alignments, all operation variants, expected-value semantics,
contended CAS, coherent set/read and publication before join. The host
value matrix uses undefined-behavior sanitization. The signed header
profile runs inline and debug consumers and checks their linked native
instruction loops with `check-dw-atomics.py`.

### Atomic initialization and introspection

`ethr_init_atomics` completes the native-only atomic setup. Every supported
width has compile-time lock-free checks, and no fallback lock array or
mutable atomic-library state exists. Initialization returns zero without
allocating, resetting existing atomic values or requiring startup-only
serialization. Calls may repeat concurrently. This implements the atomic
initializer used by upstream common initialization and the bounded native
bootstrap below. Full ERTS CPU/runtime configuration remains open.

The backend advertises native scalar and word-pair types and callable
full-barrier primitive names. Scalar names alias the existing 32-bit and
word-sized operations, with native names such as `add_return_mb` and
`and_retold_mb` mapped to their public equivalents. Public double-word
variants use the native word-pair init/set/read/CAS implementations.
The primitive implementations retain their qualified ordering and layout.

The four `ethr_native_*_ops` entry points follow OTP's null-terminated string
table ABI. The 32-bit and 64-bit inventories each contain thirteen native
`_mb` names, and the double-word inventory contains four. The optional
single-unit scalar double-word inventory is empty because this backend
exposes the word-pair native interface. Implementation-name macros let
upstream's `ethread_info` BIF describe these providers. Blocking lock
fallbacks still do not advertise native spinlocks.

Tables and strings are borrowed immutable image-lifetime storage. The
legacy `char **` result does not transfer ownership or permit writes;
callers must not modify or free either the table or its strings. The
provider does not consult live participant state or allocate snapshots.

`ethr_atomic_info.c` is the archive's eighth member. The
[atomic initialization qualification](../../docs/reports/milestones/2026-11-27-erts-atomic-initialization.md)
records native-name calls, stable tables before and after initialization,
concurrent calls, preserved counters and the existing value/code-generation
regressions through standalone and selected upstream headers.

### Standalone data barriers

`ethr_membar.h`, included by the atomic header, supplies OTP's four ordering
direction bits, `ETHR_MEMBAR`, full, write, read and dependency-read memory
barriers, and the compiler-only barrier. The interface checker compares
the ordering bits with the pinned OTP GCC backend and compiles the macros
through the standalone and selected upstream headers.

Every data-barrier variant currently uses `__sync_synchronize()`, the legacy
builtin whose full-barrier contract OTP permits for ordering at a specific
site. Compiler clobbers surround the builtin, matching OTP's LLVM safeguard.
This exceeds the weaker variants' minimum requirements. Every mask,
including zero, issues a full fence; its argument is evaluated once. Macros
remain void expressions. Existing C11 atomic operations retain their own
previously qualified fences and memory orders.

`ETHR_COMPILER_BARRIER` uses an empty volatile assembly statement with a
memory clobber. It constrains compiler reordering without adding a CPU
barrier. No `ETHR_ORDERED_READ_DEPEND` shortcut or instruction-cache/JIT
barrier is advertised. These data fences do not establish device completion
or resource retirement.

The signed header profile checks all sixteen masks, expression use and
single argument evaluation. Two participants exchange relaxed atomic
payload/flags through four publication-barrier modes before acknowledgement
and exact join. Using atomic payload avoids a C data race even if ordering
fails. The observation loops have a load bound and one monotonic deadline
per admitted publisher; no post-publication event masks the tested path.
This is a bounded test of flags with no CQ readiness source, not a production
wait policy.

`check-barriers.py` checks the linked AArch64 fixture before signing. All
twenty data-fence sites must emit `dmb ish` followed by return; the compiler
barrier must preserve the fixture's store/reload/store without emitting a
CPU barrier. The signed profile repeats these checks for its inline and
debug consumers. The [barrier qualification](../../docs/reports/milestones/2026-11-27-erts-memory-barriers.md)
records the artifacts, code generation and finite publication exercises.

## Terminal diagnostics

`ethr_diagnostics.c` implements OTP's noreturn `ethr_assert_failed` and
`ethr_fatal_error__` entry points. A failure writes its kind, source location,
function and assertion expression or numeric error, then calls native
`abort`. It requests termination of the entire execution domain; it does not
run C finalizers, turn a failing worker into an ordinary exit, release live
objects or claim physical retirement.

Formatting uses a local 240-byte buffer and one console write, without
stdio, heap allocation or `strerror` storage. File, function and expression
fields read at most 48, 40 and 64 bytes respectively and append `...` when
their field limit is reached. Control bytes become `?`; signed line/error
values include `INT_MIN` without signed overflow. A failed console write
still aborts. The runtime console remains serialized and may share buffered
output; this is not an IRQ/signal handler or a reentrant console path, and
one write does not establish atomic physical-console delivery.

OTP supplies `ETHR_ASSERT` and `ETHR_FATAL_ERROR__` through the selected
header. The standalone diagnostics header provides the same macro behavior:
release assertions do not evaluate their arguments; debug assertions
evaluate them once. Fatal error arguments are evaluated once.

Run the terminal controls in their own signed campaign:

```sh
python3 ports/libc/run-tests.py --erts-diagnostics --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/diagnostic-validation
```

The fixture retains startup's stderr lock while a worker owns a native
mutex and fails. The required diagnostic and runtime/kernel abort must
appear without a normal C exit, continuation or C finalizer. Separate
release/debug success cases check assertion argument evaluation. The host
formatter test replaces only the console and abort boundaries, covering
null and bounded nonterminated fields, control bytes, signed extremes and
console rejection; it does not qualify native abort or stdio locking.

The [qualification record](../../docs/plans/evidence/erts-terminal-diagnostics/summary.json)
passed 21 signed cases and three deployment controls on two guest CPUs.
Both terminal controls emitted their context from the worker LP and reached
runtime and kernel abort without a normal exit or finalizer. The later
survivor passed. The interface check matched 292 public functions and 33
native callable names, retained all nine archive objects, compiled normal,
inline and debug modes, and rejected all four mismatch/profile controls.
Host release and debug formatter matrices passed AddressSanitizer and
UndefinedBehaviorSanitizer. The
[serial excerpts](../../docs/plans/evidence/erts-terminal-diagnostics/serial-excerpts.txt)
preserve the terminal observations; these do not establish physical
retirement. Full thread startup and configure integration remain open.

## Native event adapter

`ethr_event.h` and `ethr_event.c` implement the event portion of the
pinned ERTS thread-library interface over the C native-worker event API.
The staged Knytos header selects this definition. The full ERTS build still
needs to select and link that backend through its build machinery.

Positive nanosecond timeouts round up to milliseconds. Zero checks
readiness immediately, and every negative timeout selects an indefinite
wait. An optional nonnegative spin count goes directly to the registered
native wait. Set and reset preserve the interface's memory barriers.
Successful waits return zero and timeout returns `ETIMEDOUT`.

Creation reports `ENOMEM` on allocation failure. Destruction returns
`EBUSY` for an admitted waiter and requires external lifetime
synchronization against new producer and waiter calls. Unexpected native
operation failures, including wait rejection and shutdown, abort the
domain. The enclosing backend must arrange a terminal set and join for
indefinite waiters during cooperative shutdown.

The standalone signed fixture compiles the adapter into its translation
unit and calls the ERTS event API. Run it through the ordinary worker
qualification with a new output directory.

```sh
python3 ports/libc/run-tests.py --picolibc-source /path/to/picolibc \
  --worker-libc --smp 2 --output target/erts/event-adapter-validation
```

## Thread-specific data adapter

`ethr_tsd.h` and `ethr_tsd.c` provide the pinned thread library's four
public keyed TSD functions. Keys use the native runtime's permanently
retired identities. Each participant's value remains borrowed through
its worker lifetime. Invalid or stale keys return `EINVAL` from set/delete
and null from get. Creation returns `EAGAIN` at the sixteen-key limit
and `EOVERFLOW` if the identity counter is exhausted.

The public key creation entry point supplies no destructor. The enclosing
backend can register its internal thread-event cleanup with
`knytos_tsd_key_create_with_destructor`. That callback runs with a cleared
key and a live participant identity before native exit. The standalone
TSD fixture combines both adapters and retains its shared argument through
join while the destructor releases the event and its containing allocation.

The [thread-specific event owner](#thread-specific-events) binds a reserved
native destructor key to its owned event list. The staged Knytos header
selects these definitions; ERTS CPU/runtime configuration remains open.

## Thread-specific events

`ethr_ts_event.h` and `ethr_ts_event.c` provide the pinned public object
fields, flags and nine lifecycle entry points. The integrated native
bootstrap reserves this key during `ethr_init` and constructs the startup
event during `ethr_late_init`. For independent adapter use, startup calls
`knytos_ethr_ts_events_init` before workers use this interface. It reserves
one native destructor key for the domain lifetime, returning `EAGAIN` for
key admission rejection and `EBUSY` on repeated initialization. Workers
cannot initialize that shared key. The option initializer described below
supplies event allocator hooks and logical main-thread bounds. Actual
ERTS runtime configuration remains open; native locks do not use reader groups.

Each adapter participant lazily owns one context containing a cached event
and its temporary duplicates. The bounded profile permits sixteen live
events per participant. Capacity rejection returns `EAGAIN`, allocation
failure returns `ENOMEM`, and construction preserves the output and
existing context on rejection. All fallible preparation precedes object
publication. Participants retain their own exact adapter generation.
Foreign native threads remain outside this profile.

Get and use mark an object busy. A busy duplicate receives a fresh native
event and copies only borrowed queue metadata, atomic flags and scalar
state. Its set/reset state is independent. Upstream peek flags are copied
too; a temporary is released only after both busy and peek claims leave.
The private ownership links remain separate from public queue links.
Borrowed `udata` must clear before disposal. Cross-thread producers borrow
the embedded event and finish their calls before the owning participant
destroys it. Readiness alone establishes no producer quiescence.

Free rejects busy, peeked or nonempty-`udata` objects with `EBUSY` and
foreign pointers with `EINVAL`. `knytos_ethr_ts_events_clear` clears the
calling participant. It may release an idle prefix before a busy rejection;
the same context retains every remaining owner for a later clear. Native
event destruction also preserves a rejected object. Usage counts change
after actual object release and supply telemetry, not lifetime authority.
Exclude concurrent producers and new uses during destruction.

Worker TSD cleanup disposes idle contexts outside runtime guards. An exit
with live claims aborts while retaining the owner graph. A later user
destructor may create a fresh context, which is cleaned in the next native
destructor pass. The native four-pass termination bound remains in force.
Startup explicitly clears its own context after last use. Exact worker
joins still fence argument and slot reuse.

Run this ownership qualification in a fresh guest through its own profile.

```sh
python3 ports/libc/run-tests.py --picolibc-source /path/to/picolibc \
  --erts-tse --smp 2 --output target/erts/thread-events-validation
```

The [thread-event qualification](../../docs/reports/milestones/2026-11-26-erts-thread-events.md)
records nested lifetimes, partial cleanup, capacity and key rejection,
cross-CPU delivery, destructor rearming and the fatal live-borrow control.

### Event late configuration

`knytos_ethr_ts_events_init_opt` accepts the pinned `ethr_late_init_data`
layout. It copies and validates options before publishing the reserved
key. Negative counts return `EINVAL`, and more than eight logical main
thread slots return `ENOTSUP` in this bounded profile. The ordinary
initializer supplies default options. Reconfiguration returns `EBUSY`.
Reader groups remain advisory for the current native read/write backend.

Contexts and list nodes use the selected `mem.std` callbacks. An incomplete
standard allocator tuple selects the complete malloc/realloc/free fallback,
as upstream does; incomplete short-/long-lived groups inherit that tuple.
The current event adapter uses only the standard group and fixed-size
allocations. Native event storage continues through the C runtime's own
allocator. Each context captures its allocator for matching disposal,
including worker TSD cleanup and explicit clear.

Callbacks supply aligned storage and consuming local deallocation, return
normally and retain their code and backing for the domain lifetime. They
run outside runtime guards. Per-participant callback guards reject
reentrant event ownership operations and status mutation with `EBUSY`;
pointer/void interfaces treat such failures as terminal. Read-only main
status and usage snapshots remain available during callbacks. Allocation
failure preserves existing owners and releases the complete unsubmitted
prefix through its captured allocator.

`ethr_get_main_thr_status` reads the cached event's flag without allocating.
No cached event means off. `ethr_set_main_thr_status` requires a cached
event and an enabled index within the captured bound; disabling clears
the flag and index. Both operate on the current participant. Temporary
duplicates copy their existing status snapshot. Clear and fresh contexts
start off. These are ERTS metadata and do not alter native admission,
placement or kernel platform classification.

The [late event configuration qualification](../../docs/reports/milestones/2026-11-27-erts-event-configuration.md)
records callback capture, preparation failure, reentry rejection, whole
fallback selection and main-status lifetime.

## Native early and late initialization

`ethr_init` and `ethr_late_init` implement the pinned public lifecycle for
the bounded native backend. Call both from startup before creating workers.
Early initialization copies creation hooks and admits the identity and
thread-event TSD registrations. One pending owner retains the unpublished
identity key; event-key rejection cancels it before returning. No hooks or
phase change is committed on rejection, so that unstarted initialization
may be retried. Successful keys remain reserved for the domain lifetime.
The atomic and mutex-library setup is stateless. Native parking ignores
the CPU-count optimization hint; this does not discover CPUs or fabricate
platform configuration.

Late initialization validates and copies allocator/main-thread options and
prepares the cached startup event with the selected allocator. Its complete
pending event owner handles allocation/event rejection. Only success
publishes immutable configuration and permits worker creation. Allocation
failure leaves the early phase and reserved keys intact, with no cached
event or published allocator configuration; a later call may retry that
unstarted preparation. Main-thread status remains explicit local metadata.

Startup receives `EACCES` for late initialization before early setup or
worker creation between the two phases, `EINVAL` for repeated successful
early/late initialization, and `ECANCELED` after the shutdown fence. Worker
initialization calls return `EACCES`. During late allocator callbacks,
reentrant initialization, thread control and handler registration return
`EBUSY`; read-only event status remains available. Private independent
bootstrap helpers cannot replace an already reserved event key or hook set.

Each admitted worker establishes its exact adapter identity and constructs
its cached event before invoking the child hook and completing the existing
parent handshake. Exit handlers can still borrow that event before native
TSD teardown. If event construction fails after native start was accepted,
the domain aborts with the worker record and prepared callback borrow
retained; it does not return a partial creation or call parent cleanup while
child initialization is uncertain. This is a terminal policy for the
current profile, not a recoverable per-thread admission error.

Normal return, explicit worker exit and detached drain use the existing
handler/TSD cleanup and exact joins. Startup explicitly clears its own event
after excluding producers and draining workers. Logical event release and
join do not establish physical root retirement. The profile supports
seven workers with default stacks; managed ERTS participant publication, actual stack
bounds, CPU/runtime data, thread progress and build integration remain open.

```sh
python3 ports/libc/run-tests.py --erts-bootstrap --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output target/erts/bootstrap-validation
```

The [native bootstrap qualification](../../docs/reports/milestones/2026-11-27-erts-native-bootstrap.md)
passed 21 signed bootstrap cases and the separate 28-case header regression,
with three deployment controls in each guest. Both use the identical
nine-member archive. The interface check matched 294 public functions and
33 native callable names, retained 327 references, compiled normal, inline
and debug modes and rejected all four mismatch/profile controls. Key
admission rollback, both allocation prefixes, copied options/hooks, automatic
events, normal/explicit exit and detached drain passed. The accepted worker
allocation-failure control aborted its domain without child/parent cleanup
or ordinary return. The existing header fixtures and four barrier/double-word
instruction checks also passed. The
[evidence manifest](../../docs/plans/evidence/erts-native-bootstrap/summary.json)
and [serial excerpts](../../docs/plans/evidence/erts-native-bootstrap/serial-excerpts.txt)
retain identities and observations, including the store limitation observed in that historical run; the subsequent
[extent correction](../../docs/reports/investigations/2026-11-28-object-store-extent-selection.md)
removes its false exhaustion.

## Bounded thread adapter

`ethr_thread.h` and `ethr_thread.c` provide startup-only create, join and
detach, self identity and identity comparison.
Seven static start records retain each callback, borrowed argument and
returned pointer until exact native join succeeds. The adapter assigns
generation-qualified identities and rejects stale joins after slot reuse.
Join rejection retains the same record and native owner for observation.

The qualified options are joinable or detached threads with the default
stack and a name of up to fifteen bytes. Explicit stack suggestions return
`ENOTSUP`. A full roster returns `EAGAIN`. Callers retain argument data
and callback code through successful join. Startup uses identity zero,
and adapter-created workers retain their identities throughout TSD
destructor callbacks.
The adapter reserves one native TSD key for its domain lifetime.

This adapter uses native worker slots 1 through 7 on LP 1 and requires a
guest with at least two CPUs. Signed thread and stack admission remains
authoritative. Background detached-thread reaping,
stack limits and thread-progress integration remain
backend work. The enclosing backend must also arrange terminal wakes and
join every worker during cooperative shutdown.

### Creation callbacks

Startup may call `knytos_ethr_threads_init` once, before the first create
attempt that reaches native submission. It copies the upstream
`ethr_init_data` callback layout. Null selects empty hooks, and omitting
this initializer also leaves the hooks empty. Registration returns
`EBUSY` after registration or creation has started, `EACCES` from a worker
and `ECANCELED` after the shutdown fence. This initializer covers the
standalone adapter; the integrated native lifecycle above uses `ethr_init`
and `ethr_late_init` instead.

Prepare runs on startup after local validation and record reservation.
Its returned pointer stays in that record through native submission.
The child establishes its adapter identity, invokes its captured child
callback and publishes completion before waking startup's private CQ.
Startup rechecks that completion after unrelated wakes and invokes parent
cleanup only after the child callback returns. A rejected native start
invokes parent cleanup without running the child callback. Preflight
rejection invokes neither callback. Parent cleanup may overlap user entry;
the child must stop using the prepared pointer before returning its hook.
Callbacks retain responsibility for their pointees and code lifetimes.

The record and exact worker owner remain retained through this handshake.
An unexpected handshake-wait error aborts the domain without returning an
unowned partial creation. Child initialization must return or abort; an
adapter thread-exit request from that callback aborts. Reentrant create,
join, detach, drain and callback registration from startup callbacks return
`EBUSY`. Callbacks run outside runtime guards. Shutdown still needs child
initialization progress before it can drain workers.
The [signed initialization qualification](../../docs/reports/milestones/2026-11-26-erts-thread-init.md)
records callback ordering, rejected-start cleanup, early wakes and the
fatal child-exit control, with the earlier thread suite repeated separately.

### Stack-limit metadata

`ethr_get_stacklimit` and `ethr_set_stacklimit` implement the pinned public
interface over participant-local borrowed metadata. Startup begins with a
null value, and each new adapter worker generation also begins with null.
Installing null returns `EINVAL`. After a non-null value is installed,
every replacement, including null, returns `EACCES`, preserving upstream
error precedence. A native worker outside the adapter has no stack-limit
slot; get returns null and set returns `EINVAL`.

Workers can install their value from the child-initialization hook. Their
value remains available through user entry, exit handlers and TSD cleanup.
Exact join or shutdown drain clears the retired record before slot reuse.
Startup retains its own value for the domain lifetime. These operations
allocate no storage and consume no additional TSD key. The caller retains
the represented stack boundary's lifetime; stack backing stays owned by
the native runtime and kernel.

Automatic discovery of native stack bounds remains open. The backend must
capture actual stack boundaries before running ERTS code that requires
non-null limits. A sampled stack pointer or sampled high-water mark does
not establish a reserved stack boundary. The signed metadata fixture uses
address markers and qualifies no native stack geometry or overflow guard.
The [signed stack-limit qualification](../../docs/reports/milestones/2026-11-26-erts-stacklimit.md)
records participant isolation, error precedence, cleanup lifetime and
fresh metadata after slot reuse.

### Thread names

Creation copies its optional name before native start and rejects names
longer than `ETHR_THR_NAME_MAX` (15 bytes) with `EINVAL`.
`ethr_setname` changes the calling thread's adapter name and ignores an
overlong input, matching the pinned interface. Null selects an empty name.
`ethr_getname` copies a consistent, null-terminated name for the supplied
generation-qualified identity. A small buffer returns `ERANGE`, an invalid
or retired identity returns `EINVAL`, and overlap with a rename returns
`EAGAIN`. Errors preserve the output buffer.

Name publication uses fixed atomic storage and one sequence check per
reader attempt. The calling thread is the sole writer while it is live.
Startup initializes the name before publication and clears its generation
after confirmed join or rejected native start. A retained thread's name
remains available during its TSD destructors. Startup has its own name
under identity zero.

### Detached custody and shutdown

Detached creation and `ethr_thr_detach` transfer result-observation interest
to the adapter. Public join rejects detached identities with `EINVAL`.
The native owner and its record remain retained until an explicit drain,
including after callback return and TSD cleanup notification.

Startup calls `knytos_ethr_threads_shutdown` after publishing terminal
predicates and wakes for every worker. The drain permanently fences new
creation, joins every retained worker and releases records after confirmed
exit. A rejected join retains that record and every remaining record for
a later drain call. Previous successful joins stay released. Repeating a
completed drain succeeds. Creation after the fence returns `ECANCELED`.

Retain callbacks, arguments and shared state through successful drain.
The drain settles both joinable and detached workers and discards their
return pointers. Callers remain responsible for any pointees they own.

### Explicit thread exit

`ethr_thr_exit(Result)` stores the worker's return pointer and enters the
native terminal exit path. TSD destructors still run with the participant's
identity and name available. A joinable worker returns its stored pointer
only after confirmed native join. Detached workers retain their record
until the shutdown drain confirms exit.

This entry point supports adapter-created workers. It aborts when called
from startup or recursively from TSD cleanup. The caller must leave no
Rust owner or guard requiring stack unwinding above the terminal C boundary.
Registered adapter exit handlers run before native TSD cleanup on both
normal return and explicit exit. Full ERTS still needs to install its own
callbacks and connect thread-progress cleanup before this boundary.

### Exit handlers

`ethr_install_exit_handler` admits up to sixteen callbacks registered by
startup. A null callback returns `EINVAL`, a full registry returns
`EAGAIN`, worker registration returns `EACCES`, and registration after
the shutdown fence returns `ECANCELED`.

Each adapter worker exit captures the published handler count and invokes
that snapshot in reverse registration order before TSD destructors. Entries
remain immutable after publication and callbacks run outside runtime
guards. Registration by startup while workers are live can affect a
later exit snapshot. Callback code must remain callable through every
retained worker's exit and drain.

An exit request from a running handler aborts the domain. A later recursive
request from TSD cleanup reaches the native recursive-exit guard. Handler
registration remains fixed storage for the domain lifetime.

## Mutex adapter

### Library initialization

`ethr_mutex_lib_init` and `ethr_mutex_lib_late_init` supply the two
mutex-library startup entry points used by OTP's common thread initializer.
They return zero without allocation, shared mutable state or changes to
existing locks. CPU counts, reader groups and main-thread counts select
spin defaults and reader arrays in upstream implementations. Native Knytos
locks park directly, maintain their own writer admission and use no such
arrays. All integer hints, including negative and extreme values, are
therefore ignored without arithmetic. These counts do not grant thread
admission, placement or main-thread status.

Calls are repeatable from registered participants before lock construction,
while owners and waiters remain live, and after disposal. They do not
initialize thread events, creation callbacks, CPU discovery or the complete
`ethr_init`/`ethr_late_init` lifecycle. Per-object option validation remains
part of each object's initializer.

The [signed qualification](../../docs/plans/evidence/erts-mutex-initialization/summary.json)
passed all 28 header-profile cases and three deployment controls on two
guest CPUs. The interface check matched 290 public functions and 33 native
callable names in normal, inline and debug modes; all four rejection
controls rejected. The lock fixture repeats early and late initialization
from startup and workers with extreme integer hints, checks unchanged
allocation counts and errno, and retains held mutex/read/write owners and
a registered condition waiter across those calls. Signaling, exact joins
and final zero-block cleanup succeed. The
[serial capture](../../docs/plans/evidence/erts-mutex-initialization/serial-excerpts.txt)
and [linked AArch64 instructions](../../docs/plans/evidence/erts-mutex-initialization/aarch64-initializers.txt)
retain the observations. The instruction capture shows both initializers
returning zero directly, with no hidden allocation or mutable setup.

### Mutex operations

`ethr_mutex.h` and `ethr_mutex.c` implement the pinned ERTS mutex
interface over native nonrecursive mutexes. Default and optional
initialization return `ENOMEM` on allocation failure and reject spin
counts below -1 with `EINVAL`. Optional spinning goes directly to the
registered native wait. The backend supports the POSIX-compliant locking
convention.

`ethr_mutex_lock` uses event-only acquisition with no artificial deadline.
The owner must eventually unlock, and the enclosing backend must arrange
that progress during shutdown. Unexpected lock or unlock errors abort
the domain. Trylock returns `EBUSY` while held, including a same-thread
attempt, and `EINVAL` for an absent native object.

Destruction requires external lifetime synchronization. It returns
`EBUSY` while ownership or waiter metadata remains live, retaining the
object on rejection. Successful destruction clears the wrapper's pointer.
Callers keep the object live throughout all waits. Native wait rejection
removes only waiter interest before the adapter takes its fatal path.
The staged header selects these types and entry points. The full ERTS
backend still needs build integration and thread-progress/shutdown
qualification.

Run the mutex, condition and read/write checks in their own signed campaign.

```sh
python3 ports/libc/run-tests.py --picolibc-source /path/to/picolibc \
  --erts-mutex --smp 2 --output target/erts/mutex-validation
```

The mutex and worker-libc profiles use separate guests. A combined
34-case campaign encountered object-store extent exhaustion while the
catalog persisted another deployment, despite free disk space. The
[qualification record](../../docs/reports/milestones/2026-11-26-erts-mutex-adapter.md)
preserves that failure and the separate repeats.

## Condition-variable adapter

`ethr_mutex.h` and `ethr_mutex.c` also provide the six `ethr_cond_*`
entry points and the upstream option layout. Initialization returns
`ENOMEM` on allocation failure and rejects spin counts below -1 with
`EINVAL`. Optional spinning goes directly to the native registered wait.
The adapter supports the POSIX-compliant signaling convention, including
signal and broadcast without holding the associated mutex. Use matching
POSIX-compliant mutex and condition options when the caller needs that
convention.

Wait requires the caller to own the mutex nonrecursively. The native
operation registers condition interest before releasing the mutex, then
waits for selection and mutex reacquisition without deadlines. Successful
return always owns the mutex. Signal selects one pending waiter and
broadcast selects all. Neither retains a token in the absence of waiters.
Callers must publish and recheck predicates under their mutex. Wake order
and lock reacquisition have no FIFO guarantee.

Unexpected wait, signal or broadcast errors abort the domain. Busy
destruction returns `EBUSY` and retains the condition. Successful
destruction clears its wrapper pointer. External lifetime synchronization
keeps both objects live throughout selection and reacquisition and excludes
concurrent entry during destruction. The enclosing backend must arrange
terminal predicates, selection, unlock and exact joins before disposal.
Full ERTS linkage and coordinated shutdown remain open.
The [signed qualification](../../docs/reports/milestones/2026-11-26-erts-condition-adapter.md)
records the condition fixtures and the separate timed-worker regression.

## Read/write mutex adapter

`ethr_rwmutex.h` and `ethr_rwmutex.c` implement the eleven upstream
read/write mutex entry points. All supported type and lifetime options
use the same native algorithm. Reader groups are unused hints, matching
OTP's pthread backend. Spin counts go directly to registered waiting.
Invalid option enums or spin counts below -1 return `EINVAL`, and
allocation failure returns `ENOMEM`.

Readers can share and nest acquisition. A queued writer blocks new
readers, while an existing reader can nest. Each read acquisition requires
one matching release. Exclusive acquisition cannot nest or upgrade a read
lock. Try-lock reports held or incompatible ownership as `EBUSY`, and an
absent native object as `EINVAL`. Both blocking acquisitions wait for
events without deadlines. Unlock notifications follow guard release;
waiters recheck lock state rather than treating a wake as acquisition.
Selection and reacquisition have no FIFO guarantee.

`ethr_rwmutex_size` reports the native heap storage beyond the embedded
wrapper, excluding allocator overhead. Busy destruction preserves the
object, and successful destruction clears its pointer. External lifetime
synchronization keeps the object live through waits and excludes concurrent
entry during destruction. Unexpected blocking or unlock errors abort the
domain after native waiter-interest withdrawal. Callers pair read/write
acquisitions with their corresponding release and supply unlock and terminal
shutdown progress before entering an indefinite wait.

Full ERTS type selection, linkage, thread progress and shutdown remain open.
The [signed read/write qualification](../../docs/reports/milestones/2026-11-26-erts-rwmutex-adapter.md)
records shared readers, both blocked access modes, heap size and fatal
foreign release, with the timed worker suite repeated separately.

## Low-level lock fallbacks

`ethr_lock.h` and `ethr_lock.c` provide the four `ethr_spin*` entry points
over `ethr_mutex`, and the six low-level `ethr_rwlock`/read/write entry
points over `ethr_rwmutex`. This follows OTP's blocking fallback model.
The types use registered event-only acquisition with the same owner,
busy-destruction and error contracts as those underlying adapters.
The backend must permit parking and provide unlock and terminal shutdown
progress at each call site. These fallbacks advertise neither native
spinlocks nor native read/write spinlocks. `ethr_compiler_barrier` uses
a C11 sequentially consistent compiler fence.

The signed archive fixture includes only the public aggregate header,
links the separate objects, and retains its shared input through exact
joins. The `--erts-mutex` profile qualifies blocking spin contention,
shared readers, blocked readers and writers, busy destruction and fatal
foreign release through these entry points.
The [archive qualification](../../docs/reports/milestones/2026-11-26-erts-lock-archive.md)
records the signed fixtures, archive members and separate-object link map.

### Integrated native early initialization

Add `--native-early-init` after `--native-sys-init`. The native `early_init`
shared by `erl_start` and `erts_knytos_early_init` now runs the reviewed fixed
constructor graph through actual platform completion and ETS/distribution tail
defaults, then returns the original unavailable CPU-discovery result. One caller
vector passes through both common parsers; full validation, canonical static
strings and cleared tails preserve argument lifetimes through return.

The [contract](../../docs/reference/erts-early-startup.md) defines phases,
containing-owner retention and the 29 → 11 → 5 argument flow. The
[step](../../docs/plans/erlang-m5-early-init.md) covers actual timer polling,
a signed-environment worker, exact join and terminal boundary controls. Success
uses INFO `erts.startup.early`. Managed registration, time supervision/refresh,
remaining emulator initialization and official VM/BEAM boot remain open.

The [qualification](../../docs/reports/milestones/2026-11-30-erts-early-init.md)
passes 191 unfiltered fixtures and three controls after a focused 21-fixture
prototype. Ten new provider omissions reject as expected. All 218 stored
payloads and the exact bitmap verify, leaving 18429 free 512-byte blocks on the
existing explicit 64 MiB disk. No resource limits or deadlines changed.

### Common time initialization and finite deadlines

Add `--native-time-core` after integrated early startup. The actual common
`erts_init_time` initializes timer pools, mutex/rwmutex and initial correction
data, then publishes readiness after its timer-resolution check. Whole upstream
modules and the [native poll backend](erts_poll_native.c) retain the original
absolute ERTS deadline through unrelated source wakes. Timeout, interruption,
wait rejection and source cancellation remain distinct.

The [contract](../../docs/reference/erts-time-core.md) defines constructor phases,
accepted backing and unsupported time-offset monitors. The
[acceptance step](../../docs/plans/erlang-m5-time-core.md) covers actual worker
clocks, finite waits and terminal preparation controls. Success emits INFO
`erts.startup.time`. Periodic correction/UTC refresh, managed participants and
timer wheels, driver dispatch and full VM/BEAM boot remain open. Ordered stop
will use the [native lifecycle contract](../../docs/reference/erts-lifecycle.md)
instead of Unix signal emulation. General native cohort shutdown remains open.

The [qualification](../../docs/reports/milestones/2026-11-30-erts-time-core.md)
passes 202 unfiltered fixtures and three controls after the corrected 22-fixture
prototype. All 229 payloads and the exact bitmap verify, leaving 9699 free
512-byte blocks. Earlier failed captures remain separate. Resource policy,
disk capacity, sample age and deadlines are unchanged.

### Pre-scheduler VM foundation

Add `--native-vm-foundation` after `--native-time-core`. The native `erl_init`
shares its first actual literal, monitor/link layout, unique/reference,
process-signal constant and time constructors with the guarded qualification
entry. See the [contract](../../docs/reference/erts-vm-foundation.md) and
[acceptance](../../docs/plans/erlang-m5-vm-foundation.md). Tests exercise tagged
literal growth and two workers generating raw identifiers, then exact joins.
Success uses INFO `erts.startup.foundation`. The following process-core step
constructs the empty process index. Live processes, atom tables, scheduler execution,
active monitor/message operations, VM/BEAM boot and orderly shutdown remain open.

The [qualification](../../docs/reports/milestones/2026-12-01-erts-vm-foundation.md)
passes 212 unfiltered fixtures and three controls after a corrected 21-fixture
focused run. All 239 stored payloads and the exact bitmap verify, leaving 34203
free 512-byte blocks on the preselected 80 MiB campaign disk. The earlier failed
shared-event fixture remains separately recorded; private per-worker gates
preserve the existing one-waiter event contract. Resource limits and deadlines
are unchanged.

### Filename policy and process-index startup

Add `--native-process-core` after `--native-vm-foundation`. The shared native
`erl_init` continuation runs actual common filename policy and process
construction: 1024 index mutexes, process TSE exit handler, the 200-block
process-list pool and an empty nonlegacy process table. Native UTF-8 is the
explicit default; startup may select Latin-1. Invalid or late policy mutation
rejects before changing fields.

The [contract](../../docs/reference/erts-process-core.md) defines phases and
runtime ownership through terminal rejection. The
[acceptance step](../../docs/plans/erlang-m5-process-core.md) checks complete
empty tables, size rounding and the real worker callback through exact join.
Success emits INFO `erts.startup.process`. Live process/table operations, atom
tables, scheduler thread entry/managed publication, VM/BEAM boot and the
native orderly shutdown bridge remain open.

The [qualification](../../docs/reports/milestones/2026-12-01-erts-process-core.md)
passes 225 unfiltered fixtures and three controls after the 24-fixture focused
run. All 252 payloads and the exact bitmap verify, leaving 21397 free 512-byte
blocks. The explicit 80 MiB disk, resource policy, sample age and deadlines are
unchanged.

### Complete scheduler-layout construction

Add `--native-scheduler-layout` after `--native-process-core`. This runs the
complete actual `erts_init_scheduling` used by native `erl_init`. The fixed
profile constructs three run queues, four sleep-info entries, three scheduler
records/register blocks, two dirty shadows, auxiliary queues, migration/suspend
state and real task/port pools. No scheduler/aux thread starts, scheduler TSD
stays null and managed registration remains rejected.

The [contract](../../docs/reference/erts-scheduler-layout.md) defines phase
fences, accepted-object retention and unstarted callback lifetimes. The
[acceptance](../../docs/plans/erlang-m5-scheduler-layout.md) checks actual layout
and unchanged progress through a native worker's exact join. Success emits
INFO `erts.startup.schedulers`. Thread entry, managed publication, active
queues, timer wheels, process/port/driver dispatch, later constructors, atom
tables, VM/BEAM boot and the native orderly shutdown bridge remain open.

The [qualification](../../docs/reports/milestones/2026-12-02-erts-scheduler-layout.md)
passes 240 fixtures and three controls in one sequential rolling guest, with
239 confirmed preceding domain retirements. All 264 persisted payloads and the
exact bitmap verify. Immutable digest-keyed versions support successive signed
generations of one identity; this does not qualify 240 concurrently desired
owners or the native OTP shutdown bridge. The earlier failed unique-identity
campaign remains separately captured.

### Post-scheduler initialization

Add `--native-post-scheduler` after `--native-scheduler-layout`. Native `erl_init`
and qualification share the actual late time hook, unbound topology map, GC
heap-size table/statistics/mutex/request pool, late allocator hook and heap
normalization. A native worker reads every immutable heap boundary before exact
join, with null scheduler TSD and unchanged progress/layout. Invalid native heap
lookup rejects before uninitialized or out-of-range table access.

The [contract](../../docs/reference/erts-post-scheduler.md) and
[acceptance](../../docs/plans/erlang-m5-post-scheduler.md) retain phase fences and
private callback/held-lock ownership on failure. Success emits INFO
`erts.startup.post`. CPU discovery/binding, active GC/statistics requests,
managed callbacks, scheduler execution, atom/emulator startup, BEAM execution
and native orderly shutdown remain open.

The [qualification](../../docs/reports/milestones/2026-12-02-erts-post-scheduler.md)
passes 255 fixtures and three controls after the 26-fixture focused run. All
279 disk payloads and the exact bitmap verify; 254 confirmed preceding domain
retirements qualify the sequential rolling workload. The 96 MiB disk, policy,
clock sample age and deadlines are unchanged.

### Code-table foundation

Add `--native-code-foundation` after `--native-post-scheduler`. The actual
`erl_init` and qualification share debugger setup, code indices/permissions and
three empty staged fun tables. Each owns its actual hash and directory, with no
fun objects. A worker reads their real lock/atomics and joins exactly. The complete
interpreter module compiles and supplies its real unloaded-fun sentinel data;
opcodes remain uninitialized and no interpreter loop executes.

The [contract](../../docs/reference/erts-code-foundation.md) and
[acceptance](../../docs/plans/erlang-m5-code-foundation.md) define retained hash/
directory prefixes on rejection. Success emits INFO `erts.startup.code`.
Atom initialization follows below; code loading, active permissions/barriers, fun
objects/invocation, managed scheduling, interpreter/BEAM execution and native
orderly shutdown remain open.

The [qualification](../../docs/reports/milestones/2026-12-02-erts-code-foundation.md)
passes 270 fixtures and three controls after the 26-fixture focused run. All
294 disk payloads and the exact bitmap verify; 269 confirmed preceding domain
retirements qualify the sequential workload. The 96 MiB disk, policy, clock
sample age and deadlines are unchanged.

### Atom initialization and fixed binary factories

Add `--native-atom-core` after `--native-code-foundation`. The actual atom
constructor initializes the generated predefined names through original hash,
index, literal and binary providers. Startup insertion validates ASCII/UTF-8/
long names; native workers look up atoms under the real rwlock and join exactly.

The complete message/bitstring modules retain the common static-factory and
inline/reference-counted binary paths. Native mode/capacity checks reject growth
before process/message cleanup paths. An experiment keeps its actual binary
reference until exact joins and consumes it explicitly afterwards.

The [contract](../../docs/reference/erts-atom-core.md) and
[acceptance](../../docs/plans/erlang-m5-atom-core.md) define retained private/
hash-owned prefixes on rejection. Success emits INFO `erts.startup.atoms`.
General factory growth/cleanup, managed creation, remaining VM tables,
interpreter/BEAM execution and orderly OTP shutdown remain open.

The [qualification](../../docs/reports/milestones/2026-12-02-erts-atom-core.md)
passes 285 fixtures and three controls after the 26-fixture focused run. All
309 persisted payloads and the exact bitmap verify; 284 confirmed preceding
domain retirements qualify the sequential workload. The campaign preselects
a 112 MiB disk while retaining the existing policy, sample age and deadlines.


### Empty VM tables and message-reference pool

Add `--native-table-core` after `--native-atom-core`. The actual export/record/
module/registration constructors initialize their empty tables and locks, then
the actual message constructor initializes its scheduler-preferred reference pool.
Native workers use upstream empty-table lookups, retaining an unpublished fallback
message reference through exact join and actual release. Scheduler TSD stays null;
the scheduler pool remains idle.

The [contract](../../docs/reference/erts-table-core.md) and
[acceptance](../../docs/plans/erlang-m5-table-core.md) define retained accepted
hash/directory/lock prefixes on rejection. Success emits INFO `erts.startup.tables`.
Active table mutation, process/port registration, scheduler pool consumption,
message delivery, later runtime constructors, interpreter/BEAM execution and
orderly OTP shutdown remain open.


The [qualification](../../docs/reports/milestones/2026-12-02-erts-table-core.md)
passes 303 fixtures and three controls after the corrected 29-fixture focused
run. All 327 persisted payloads and the exact bitmap verify; 302 confirmed
preceding domain retirements qualify the sequential workload. The campaign
preselects a 128 MiB disk while retaining policy, sample age and deadlines.


### BIF metadata and disabled dynamic loading

Add `--native-bif-core` after `--native-table-core`. The actual info constructor
creates nine startup exports/shared fun literals, the original process-info key
list and a `{knytos,native}` OS tuple. Workers use actual export lookups and borrow
the original metadata through exact join. Trampoline opcodes remain uninitialized.

The complete pinned loader adapter supplies its no-DDLL branches: open, lookup,
initializer lookup and close reject without adopting resources or changing outputs.
Kernel-release metadata has no runtime observation yet; the native query branch
raises `notsup` and has not executed as a BIF. The [contract](../../docs/reference/erts-bif-core.md)
and [acceptance](../../docs/plans/erlang-m5-bif-core.md) define retained private/
hash-owned prefixes and temporary buffers on rejection. Success emits INFO
`erts.startup.bifs`. Interpreter/BEAM execution, general code mutation, driver/NIF
operation, managed scheduling and orderly OTP shutdown remain open.


The [qualification](../../docs/reports/milestones/2026-12-02-erts-bif-core.md)
passes 320 fixtures and three controls after the 28-fixture focused
run. All 344 persisted payloads and the exact bitmap verify; 319 confirmed
preceding domain retirements qualify the sequential workload. The campaign
keeps the 128 MiB disk, policy, sample age and deadlines.


### Native term hashes and static maps

Add `--native-term-core` after `--native-bif-core` to build complete actual
term-hashing, map, arithmetic, I/O and node-table providers. The retained closure
uses real arithmetic zero and I/O/node globals; it does not initialize port/node
tables or the interpreter. Actual static factories construct flatmaps/HAMTs;
41 independent OTP portable hash vectors cover numbers, atoms, nested terms,
binaries, unaligned bitstrings and maps. Qualification requires host OTP 29
`escript` and host `clang`; their paths, versions/source identity and executable
hashes are captured separately from the pinned target toolchain. Internal hashes
are within-runtime checks, with no cross-version value claim.

The shared pinned IOV helper corrects final tail length from the last fragment
to the accumulated bytes. A complete original provider remains a native control,
and exact extracted host bodies reproduce the defect. Other modules are
byte-preserved. Incremental work budgets are soft twelve-byte units, not strict
latency/readiness guarantees. See the [contract](../../docs/reference/erts-term-core.md),
[acceptance](../../docs/plans/erlang-m5-term-core.md) and
[qualification](../../docs/reports/milestones/2026-12-02-erts-term-core.md).

Accepted stacks/scratch, factory regions, binary references and worker borrows
remain owned through terminal rejection. Exact join precedes explicit normal
binary release; general factory cleanup stays open. Success emits `erts.terms`,
while the original-provider control emits `erts.terms.control` through the common
console. Interpreter/BEAM execution, managed scheduling and orderly OTP shutdown
remain open.


The [qualification](../../docs/reports/milestones/2026-12-02-erts-term-core.md)
passes 331 fixtures and three controls after the corrected 22-fixture focused
run. All 355 persisted payloads and the exact bitmap verify; 330 confirmed
preceding domain retirements qualify the sequential workload. The campaign
preselects 144 MiB from the previous 128 MiB / 16664-free-block result, keeping
policy, clock sample age and deadlines.


### Native empty catch and code-range storage

Add `--native-code-storage` after `--native-term-core` to build complete actual
loader, catches and code-range modules. Their shared `init_load` constructor
creates three catch pools sharing 1024 slots, three empty range sets and the
actual eight-pointer literal scratch vector. Empty tables retain backing.
Startup/worker function-info/address lookups return absent without null-array
arithmetic. Empty catch-slot reads reject before uninitialized contents are read.

Constructor entry is startup-only, once, after BIF metadata with no progress
participants. Accepted prefixes and original backing survive terminal rejection,
including a busy worker/TSE and pending timer. Exact worker join precedes ordinary
C plain-backing disposal. Staging, insertion, deletion and purge reject at native
entry while their complete operation owners remain unqualified. See the
[contract](../../docs/reference/erts-code-storage.md),
[acceptance](../../docs/plans/erlang-m5-code-storage.md) and
[qualification](../../docs/reports/milestones/2026-12-02-erts-code-storage.md).

Success emits INFO `erts.code.storage` through common console framing.
Independent capture/sinks, code loading/retirement, interpreter/BEAM execution,
managed scheduling and orderly OTP shutdown remain open.


The [qualification](../../docs/reports/milestones/2026-12-02-erts-code-storage.md)
passes 349 fixtures and three controls after the 29-fixture focused
run. All 373 persisted payloads and the exact bitmap verify; 348 confirmed
preceding domain retirements qualify the sequential workload. The campaign
preselects 160 MiB from the previous 144 MiB / 32242-free-block result, keeping
policy, sample age and deadlines.


### Native value copying and interpreter lookups

Add `--native-value-copy` after `--native-code-storage` to build complete actual
`copy.c` and `beam_common.c`, both byte-preserved from the pin. The real flat
sizer and nonsharing copier produce startup and worker copies of all 41 existing
value vectors on caller-owned static factory regions. Actual map helpers cover
ordinary/prehashed flatmap/HAMT lookup and deep equal compound keys; the real fun
predicate reads the nine existing trap-fun literals without invoking them.

Three original normal binary references and four per copy generation remain
owned through exact worker join. A full header/identity/atomic-refcount census
precedes explicit worker, startup-copy and original release. Stack allocation/
reallocation and static-factory capacity rejection retain accepted graphs,
regions, scratch, busy worker/TSE, timer and original backing through terminal
abort. No generic factory/node cleanup or resource-bearing finalizer is added.
See the [contract](../../docs/reference/erts-value-copy.md),
[acceptance](../../docs/plans/erlang-m5-value-copy.md) and
[qualification](../../docs/reports/milestones/2026-12-03-erts-value-copy.md).

Success emits INFO `erts.values`. Independent capture/sinks, Process/message/
shared copying, PID/port/ref/fun copying, writable/magic binaries, literal purge,
interpreter/BEAM execution, managed scheduling and orderly OTP shutdown remain
open.


The [qualification](../../docs/reports/milestones/2026-12-03-erts-value-copy.md)
passes 358 fixtures and three controls after the 20-fixture focused
run. All 382 persisted payloads and the exact bitmap verify; 357 confirmed
preceding domain retirements qualify the sequential workload. The campaign
keeps 160 MiB from the previous 44482-free-block result, retaining
policy, sample age and deadlines.


### Transactional native binary I/O queues

Add `--native-io-queue` after `--native-value-copy` to build complete actual
`erl_io_queue.c` with a shared transactional append/prepend correction. One
preparation owns captured vectors, new binary copies and both capacity buffers.
Rejection preserves accepted queue work and caller input; commit cannot reject.
Captured snapshots protect inputs obtained from the queue's own peek storage
before growth invalidates that peek. Complete drain retains capacity; clear
consumes remaining binary/vector backing once.

Actual normal/driver allocators, byte queues and reference counts execute from
startup and a worker, without a Port or NIF callback. Allocation failure, native
span/count validation and worker retention are qualified. Two complete-original-
provider controls record null normal-mode prepend backing and a partial append
whose vector bytes disagree with its byte counter, without reading invalid
payloads or retrying ambiguous work. See the
[contract](../../docs/reference/erts-io-queue.md),
[acceptance](../../docs/plans/erlang-m5-io-queue.md) and
[qualification](../../docs/reports/milestones/2026-12-03-erts-io-queue.md).

Success emits INFO `erts.ioq`; original-provider controls emit
`erts.ioq.control`. Independent capture/sinks, iodata conversion, resource-bearing
magic/writable binaries, active Port/NIF dispatch, transport readiness,
interpreter/BEAM execution, managed scheduling and orderly OTP shutdown remain
open. The shared source changes are intentional; a full nonnative runtime is
not qualified by this increment.


The [qualification](../../docs/reports/milestones/2026-12-03-erts-io-queue.md)
passes 376 fixtures and three controls after the 29-fixture focused
run. All 400 persisted payloads and the exact bitmap verify; 375 confirmed
preceding domain retirements qualify the sequential workload. The campaign
preselects 192 MiB from the previous 160 MiB / 21381-free-block result, keeping
policy, sample age and deadlines.

## Partial native trace metadata

Select `--native-trace-metadata` after `--native-io-queue`. Complete actual
`erl_trace.c`, `erl_bif_trace.c` and `beam_bp.c` supply real legacy-session,
lock/counter, empty tracer-hash, logger/profile and breakpoint metadata.
`erts_knytos_init_trace_metadata` is explicitly partial; full trace/BIF
initialization rejects before managed dispatcher or opcode-dependent trap
activation. Worker reads retain metadata/tuple borrows through exact join.
Constructor faults retain complete prefixes through terminal abort. See the
[contract](../../docs/reference/erts-trace-metadata.md) and
[qualification](../../docs/reports/milestones/2026-12-03-erts-trace-metadata.md).
INFO `erts.trace.metadata` still uses common console framing; independent
capture and sinks remain open.

Qualification passes 30 focused and 395 full
rolling fixtures, each with three controls. Post-stop inspection verifies all
419 persisted payloads and the exact bitmap;
394 preceding exact-root retirement receipts
are checked. The interpreter dependency consumer still rejects with
29 unresolved symbols; official interpreter
and BEAM execution remain open.

## Unpublished pseudo-process values

Select `--native-process-values` after `--native-trace-metadata`. Complete actual
process/dictionary/operator/guard providers supply the upstream empty-process
constructor, dictionary BIFs/copying and bounded BIF helpers. The PID stays invalid
and the real process table stays empty. Caller heaps, dictionary, plain fragments
and copied regions remain owned through exact worker join and actual
pseudo-process cleanup. Dictionary GC and live-process deletion reject explicitly.
See the [contract](../../docs/reference/erts-process-values.md) and
[qualification](../../docs/reports/milestones/2026-12-03-erts-process-values.md).
INFO `erts.process.values` remains common-console logging; independent capture
and sinks remain open.

Qualification passes 21 focused and 405 full
rolling fixtures, each with three controls. Post-stop inspection verifies all
429 persisted payloads and the exact bitmap;
404 preceding exact-root retirement receipts
are checked. The interpreter dependency consumer still rejects with
21 unresolved symbols; official interpreter
and BEAM execution remain open.

## Tuple/list BIFs and logical process memory

Select `--native-tuple-bifs` after `--native-process-values`. Complete actual
`bif.c` and `erl_process_dump.c` supply exact tuple/list operations and
private-queue memory accounting on the real unpublished pseudo-process.
Copied dictionaries are checked after worker source replacement. BADARG
fragments stay owned; exact join precedes actual plain-fragment cleanup.
Actual opcode readiness gates trap construction, and transit signal accounting
rejects before observation. Send/group-leader mutation and managed execution
remain unqualified. See the [contract](../../docs/reference/erts-tuple-bifs.md)
and [qualification](../../docs/reports/milestones/2026-12-03-erts-tuple-bifs.md).
INFO `erts.bif.tuples` carries logical memory values in common console framing;
independent capture and sinks remain open.

Qualification passes 19 focused and 413 full
rolling fixtures, each with three controls. Post-stop inspection verifies all
437 persisted payloads and the exact bitmap;
412 preceding exact-root retirement receipts
are checked. The interpreter dependency consumer still rejects with
19 unresolved symbols; official interpreter
and BEAM execution remain open.

## Nonyielding iolist helpers

Select `--native-iolist` after `--native-tuple-bifs`. The complete actual
`erl_iolist.c` supplies public nonyielding sizing and byte conversion. Shared
corrections validate zero-capacity input, check capacity multiplication and
release traversal backing on nonyielding accumulated-size overflow. The last
path is source-reviewed; native tests cover practical stack disposal, exact
bytes/binary views, partial-error prefixes and terminal allocation retention.
A complete original provider records the zero-capacity counterexample. Exact
worker join precedes release of two known normal binary headers. See the
[contract](../../docs/reference/erts-iolist.md) and
[qualification](../../docs/reports/milestones/2026-12-03-erts-iolist.md).
INFO `erts.iolist`/`erts.iolist.control` remain common-console logging; independent
capture and sinks, yielding BIFs/iovecs and managed execution remain open.

Qualification passes 19 focused and 421 full
rolling fixtures, each with three controls. Post-stop inspection verifies all
445 persisted payloads and the exact bitmap;
420 preceding exact-root retirement receipts
are checked. The interpreter dependency consumer still rejects with
17 unresolved symbols; official interpreter
and BEAM execution remain open.

## Bounded literal-reference scans

Select `--native-literal-scan` after `--native-iolist`. The complete actual
`beam_bif_load.c` supplies bounded literal-reference helpers and empty-module
lookup. Shared corrections skip absent ranges before pointer arithmetic and
include direct argument registers in the reduction bound. The real unpublished
Process and global empty-tuple literal support positive/negative scans without
managed GC. Native code-lifecycle construction, active purge, literal release
blocking and collection remain gated. See the
[contract](../../docs/reference/erts-literal-scan.md) and
[qualification](../../docs/reports/milestones/2026-12-03-erts-literal-scan.md).
INFO `erts.literal.scan` uses common-console framing; independent sinks remain open.

Qualification passes 18 focused and 428 full
rolling fixtures, each with three controls. Post-stop inspection verifies all
452 persisted payloads and the exact bitmap;
427 preceding exact-root retirement receipts
are checked. The interpreter dependency consumer still rejects with
10 unresolved symbols; official interpreter
and BEAM execution remain open.

## Code-lifecycle metadata

Select `--native-code-lifecycle` after `--native-literal-scan`. The actual
`beam_bif_load.c` constructor initializes release/purge locks, aligned counter
backing, empty state and two metadata exports. A once-only wrapper and a bounded
continuation of the real `export.c` owner precede publication; general export
creation remains closed. Actual request-limit atomics support startup and worker
access after readiness. Managed collector/purger/GC and code publication remain
open. See the [contract](../../docs/reference/erts-code-lifecycle.md) and
[qualification](../../docs/reports/milestones/2026-12-03-erts-code-lifecycle.md).
INFO `erts.code.lifecycle` uses common-console framing; independent sinks remain open.

Qualification passes 26 focused and 443 full
rolling fixtures, each with three controls. Post-stop inspection verifies all
467 persisted payloads and the exact bitmap;
442 preceding exact-root retirement receipts
are checked. The interpreter dependency consumer still rejects with
10 unresolved symbols; official interpreter
and BEAM execution remain open. The first export's generated-consumer header
omission is retained separately from the fresh passing export.

## Inactive native-function wrappers

Select `--native-nfunc` after `--native-code-lifecycle`. The complete actual
`erl_nfunc_sched.c` and `erl_process.c` qualify unused wrapper allocation, reuse,
replacement and destruction with actual lazy Process PSD publication. Shared
initialization sets the fresh NIF owner to NULL. Native empty-process cleanup
rejects live PSD before teardown and consumes only empty unpublished PSD after
borrows end. A pinned original-body control observes poisoned owner bytes before
repair and real corrected cleanup. See the [contract](../../docs/reference/erts-nfunc.md)
and [qualification](../../docs/reports/milestones/2026-12-03-erts-nfunc.md).
INFO `erts.nfunc`/`erts.nfunc.control` remain common-console logging; independent
sinks and managed native-function scheduling remain open.

Qualification passes 22 focused and 454 full
rolling fixtures, each with three controls. Post-stop inspection verifies all
478 persisted payloads and the exact bitmap;
453 preceding exact-root retirement receipts
are checked. The interpreter dependency consumer still rejects with
9 unresolved symbols; managed native-function
scheduling and official interpreter/BEAM execution remain open.

### Generated guard dispatch and binary slicing

Select `--native-guard-dispatch` after `--native-nfunc`. Actual OTP-generated
bindings retain 73 guard entries; source regeneration checks the complete
553-entry catalog. Complete guard/binary providers execute bounded operations
and binary slices through a real unpublished Process and exact worker join.
The [contract](../../docs/reference/erts-guard-dispatch.md) defines input BinRef
borrows, plain-fragment cleanup and late length-dispatch rejection; the
[report](../../docs/reports/milestones/2026-12-03-erts-guard-dispatch.md) records
qualification. Compiling the full catalog does not qualify its remaining
handlers or official interpreter execution. INFO `erts.guard.dispatch` uses
common-console framing; independent sinks remain open.

Qualification passes 20 focused and 463 full
rolling fixtures, each with three controls. Post-stop inspection verifies all
487 persisted payloads and the exact bitmap;
462 preceding exact-root retirement receipts
are checked. The full-registry interpreter probe exposes
201 unresolved symbols; its expanded closure
remains unqualified.

### Environment string-term BIFs

Select `--native-env-bifs` after `--native-guard-dispatch`. Complete actual OS BIF,
common environment and binary providers use the actual Unicode helpers for
get/put/unset/enumeration. Bounded native inputs, independent result lists and
accepted temporary/fragment prefixes follow the
[contract](../../docs/reference/erts-env-bifs.md); the
[report](../../docs/reports/milestones/2026-12-04-erts-env-bifs.md) records
qualification. Common timestamp and signal rejection execute. Unix PID semantics,
port environments and official interpreter execution remain open. INFO
`erts.env.bifs` uses common-console framing; independent sinks remain open.

Qualification passes 18 focused and 470 full
rolling fixtures, each with three controls. Post-stop inspection verifies all
494 persisted payloads and the exact bitmap;
469 preceding exact-root retirement receipts
are checked. The full-registry interpreter probe still rejects with
187 unresolved symbols; official interpreter
execution and managed binary continuations remain open.

### Native math BIFs

Select `--native-math-bifs` after `--native-env-bifs`. The complete actual math
provider supplies all 24 entry points. Stored numeric vectors and exact cases
exercise native term allocation, integer conversion, subnormals, signed zero and
error ownership. Finite ERANGE results remain valid; EDOM fallback retains its
late float fragment. See the [contract](../../docs/reference/erts-math-bifs.md)
and [qualification](../../docs/reports/milestones/2026-12-04-erts-math-bifs.md).
Actual SDK selection accounts for both strong C and weak Rust math definitions.
INFO `erts.math.bifs`/`erts.math.control` use common-console framing; independent
sinks and official interpreter execution remain open.

Qualification passes 17 focused and 476 full
rolling fixtures, each with three controls. Post-stop inspection verifies all
500 persisted payloads and the exact bitmap;
475 preceding exact-root retirement receipts
are checked. The full-registry interpreter probe still rejects with
163 unresolved symbols; managed arithmetic
and official interpreter execution remain open.
