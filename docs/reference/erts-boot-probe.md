# Experimental official BEAM execution

The opt-in boot profile executes OTP 29.1.2's actual interpreter on native
AArch64 Knytos. The default authenticated `knytos_boot_probe:run/0` computes a
recursive sum and prints `{knytos_beam_boot,500500}`. The `messages` workload
spawns an Erlang child, checks 1,000 round trips and exercises timer delivery,
cancellation and receive deadlines. The `otp` workload runs a real upstream
supervisor and gen_server with synchronous calls, casts and OTP system messages.
The `restart` workload adds ordinary process exit, supervised child replacement
and tree shutdown. The `application` workload runs two real application
load/start/stop cycles with embedded configuration. The `init` workload adds
upstream init argument parsing, an authenticated embedded boot script, startup
notification and the real kernel-process controller handshake. The `logger`
workload starts the real OTP logger service and routes independent log-ID
streams beside an aggregate console stream. The `code` workload starts the
actual code server and loads two previously unloaded modules from signed image
bytes through public code APIs. The `io` workload adapts standard output/error
to structured log records and rejects interactive input. The `file` workload
runs real OTP file services over an authenticated read-only release image.
The `kernel` workload combines those services under the actual minimal kernel
application and supervisor trees. The `release` workload starts stdlib and
autoloads a supervised application from signed `.app`/BEAM files. All twelve
end with `erlang:halt(abort)`. A separate `service` workload packages a supplied
application and remains running after boot.
The [first execution report](../reports/milestones/2026-12-04-erts-first-beam.md)
records the signed run and preceding failures. M5 remains in progress.
The [message/timer report](../reports/milestones/2026-12-04-erts-message-timers.md)
records the subsequent live-process workload. The
[supervised-service report](../reports/milestones/2026-12-04-erts-otp-service.md)
records the first OTP service and the preceding failed attempts. The
[process-exit report](../reports/milestones/2026-12-04-erts-process-restart.md)
records supervised restart and dedicated OTP log routing. The
[application report](../reports/milestones/2026-12-04-erts-application.md)
records application-controller startup and lifecycle callbacks. The
[init-script report](../reports/milestones/2026-12-04-erts-init-script.md)
records execution through the actual upstream init process. The
[logger-service report](../reports/milestones/2026-12-04-erts-logger-service.md)
records public handler configuration and separate/aggregate event routing. The
[code-server report](../reports/milestones/2026-12-05-erts-code-server.md)
records immutable-image acquisition and managed module loading. The
[headless I/O report](../reports/milestones/2026-12-05-erts-log-io.md) records
standard-I/O compatibility over native log streams. The
[file-image report](../reports/milestones/2026-12-05-erts-file-image.md) records
public file APIs, cursor ownership and provider-loss behavior.

## Build and run

Start with the configured, qualified native math export produced by the
[math BIF workflow](../plans/erlang-m5-math-bifs.md). Its archive, SDK and
configured-source identities are checked before copying it. The original
export is never patched or rebuilt in place.

```sh
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-erts-export \
  --output /tmp/erts-boot-build --erlc /path/to/otp29/erlc

python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-boot-build/beam-boot.elf \
  --picolibc-source /path/to/picolibc --smp 2 \
  --disk-size-mib 64 \
  --resource-policy "$PWD/crates/catten/src/resource_policy/deployment_campaign_256.rs" \
  --output /tmp/erts-boot-run
```

Use a fresh output directory for each build or campaign. Development iterations
may add `--erts-boot-probe-only`, which omits the ordinary C controls and retains
signature acceptance/tamper rejection. The normal campaign includes the C
controls and survivor. The runner verifies the unsigned ELF against its adjacent
build manifest, then signs and deploys it through the ordinary scoped launcher.
An Erlang verdict alone is insufficient: the expected ERTS abort diagnostic and
kernel abort of that exact launched ASID must also appear.

Add `--workload messages` to the build command to select
`knytos_message_probe`. The current build manifest must explicitly identify
`workload` as `boot`, `messages`, `otp`, `restart`, `application`, `init`,
`logger`, `code`, `io`, `file` or `kernel`; missing or unknown selections reject before
campaign creation. The runner selects the corresponding fixed Erlang verdict
and records the workload in its result. The default build still produces the
original byte-identical arithmetic executable.

The builder records commands, source/object/archive hashes, module/compiler
identities and the final link map. It rebuilds all selected providers with
`ERTS_KNYTOS_BOOT_PROBE`, including callers that inline heap-factory code.
Bundled zlib, PCRE and Ryu are target builds. Socket/terminal NIFs and Unix crash
dump code are excluded. There are no substitute interpreter or BIF providers.

## Execution and ownership

The experimental entry composes the existing constructor chain, initializes
the real opcode/BIF table and term formatter, loads the actual pinned `erlang`
preload followed by the probe, and commits the real code index. The `erlang`
preload activates BIF export stubs. Its bytes must match OTP's pinned Git blob
`f5fd07888d8a38969331f462a5a355301b600b59`. All preloads are embedded in read-only
ELF storage covered by the executable signature; no external module reader or
unauthenticated code search is added.

The first process uses `erl_create_process` with upstream's empty-parent
bootstrap contract. Actual scheduler records, run queues, thread-progress
registration and interpreter entry execute. The default six participants are startup,
one normal scheduler, dirty CPU scheduler, dirty I/O scheduler, auxiliary worker
and system-message dispatcher. The opt-in [two-scheduler profile](#two-normal-schedulers)
adds one normal scheduler within the same native capacity. Startup becomes the real managed poll
participant and retains the sole CQ-zero reader. Native workers use the SDK's
admitted default stacks. A managed poll wait uses real prepare/finalize-wait
transitions; admission rejection is terminal rather than an outer-loop retry.

Root VM state and the native roster have runtime lifetime. The experiment
ends by explicit whole-domain abort, without attempting C graph teardown or
claiming scheduler joins. In `boot`, `messages` and `otp`, unexpected Erlang
process exit is diagnosed and rejected at entry to ordinary exit cleanup. The
separate `restart`, `application`, `init`, `logger`, `code` and `io` selections enable upstream process-local
teardown. No
snapshot, printed result or
thread-progress value authorizes stack, literal, NIF or physical reclamation.
The existing C16/C18 owner families still apply.

## Message and timer workload

`knytos_message_probe` uses two Erlang processes on the existing single normal
ERTS scheduler. It echoes tuples, lists and 260-byte binaries in 1,000 sequential
round trips, checks the child's count and checksum, and preserves an unrelated
mailbox message through selective receive. The child then remains alive in a
receive loop through whole-domain abort.

Timer checks cover self delivery after 25 ms, cancellation of an already-fired
timer, cancellation of a pending 60-second timer, and delivery to the child
followed by its reply. A 100 ms selective receive runs while 50 unrelated timer
messages are scheduled over one second. Acceptance requires 100–749 ms elapsed,
at least two unrelated messages retained, and some future timers still available
for cancellation. Remaining noise timers are cancelled and queued noise is
drained. The final run observed 103 ms, five unrelated messages and 45 cancelled
future timers. This finite functional bound is not a throughput benchmark.

Successful completion prints
`{knytos_beam_messages,1000,500500,timers_pass}`. The campaign records the
observed elapsed time and message/cancellation counts alongside the build and
signed-image identities. These are normal execution observations, with the
same runtime-lifetime graph and explicit abort policy as the arithmetic probe.

`erts.boot` carries structured startup records. Formatted native runtime text
uses the Knytos severity/log-ID API under `erts.runtime` because this headless
profile has no OTP logger process. Erlang's `display/1` uses the real term
formatter and common console. This is a text-diagnostic bridge; OTP logger
events with term arguments use dedicated handlers in the `restart`,
`application`, `init` and `logger` selections below. Independent files and network sinks remain open.

## Supervised OTP service

Add `--workload otp` to embed the probe, its supervisor and counter server,
plus eleven upstream support modules. Every upstream BEAM file is checked
against its Git blob from the pinned OTP checkout. `erts_internal` and
`persistent_term` come from the preloaded directory; the other nine come from
OTP's shipped bootstrap libraries. The capsule uses those actual upstream
implementations, with no replacement supervisor, gen_server or system-message
handlers. The manifest records each module's origin and digest. The larger
modules load first to reduce transient decode pressure.

This selection consistently compiles the experimental core and C entry with
upstream `SMALL_MEMORY`. It disables alloc-util allocators by default, reduces
timer preallocation and selects 12-bit timer wheels instead of 14-bit wheels.
The reviewed native argument profile still applies. This is a finite workload
within the existing 4 MiB launch heap, not a general heap-capacity solution or
a throughput claim. The restart/application/init/logger/code/io selections share this profile; arithmetic and messaging
keep their original compiler profile.
Per-module C allocation diagnostics use `erts.boot`; their requested-byte
counters exclude allocation headers and other Rust heap users.

`knytos_otp_probe` starts a real `supervisor` with one permanent worker. It
checks `which_children`, performs 1,000 `gen_server:call` increments totalling
500500, casts an additional 10, and requires a subsequent call to return 500510.
It exercises `sys:get_state`, suspend, state access while suspended, resume and
a subsequent call. Child specification/count queries validate the live
supervision structure, and a 25 ms timer addressed to the server must produce
a reply containing the state. Success prints
`{knytos_beam_otp,1000,500510,supervision_pass}`.

The supervisor and server stay alive until explicit domain abort. No child
restart, ordinary process exit, application controller or kernel application
boot is qualified. The logger modules supply their real default-level checks;
there is no running OTP logger service or claim of OTP event-sink delivery.

## Process exit, restart and OTP log routing

Add `--workload restart` to select the small-memory process-exit capsule.
This selection, `application`, `init` and `logger` apply
`otp-29.1.2-process-exit-probe.patch` after the
common experimental patch. It removes the two process-exit fences and runs
upstream's actual exit continuation and deletion body. The complete process
state remains under upstream locks/references across continuation yields,
link/monitor notifications, heap/off-heap disposal and deferred refcount work.
The boot/message/OTP-service selections retain their exit fence. No native worker exits or OS memory
mapping changes are added.

The workload executes 32 normal monitored exits with an unread binary message,
a dictionary-held 8 KiB binary and a pending timer. It then kills and replaces
32 permanent gen_server workers, checking `DOWN` reasons, new PIDs, zeroed state,
child identity and cancellation of all 64 exit-associated timers. Finally it
stops the supervisor tree and observes both worker and supervisor termination.
Success prints `{knytos_beam_restart,32,32,cleanup_pass}`. The runner requires
66 distinct `erts.process` records emitted after actual process-local cleanup.
These records do not prove final process-structure refcount release, native
scheduler joins, physical frame retirement or full VM teardown.

The capsule adds pinned upstream `ets` and `logger_backend` modules. The probe
owns the real logger ETS table and uses upstream `logger_config` to bootstrap
primary/handler configuration. The actual logger backend routes each supervisor
report to a dedicated Erlang handler configured with a recipient PID. The probe
checks all 32 reports' level, supervisor PID, OTP/SASL domain, killed reason and
offending child PID. This preserves term-valued events separately from console
output. It does not start `logger_server` or qualify the public logger management
API, persistence, files or network sinks. Native lifecycle text uses the
separate structured ID `erts.process`.

Restart manifests must explicitly select both `process_exit` and
`small_memory` as true. Missing/disabled selections reject before campaign
creation. The graph remaining after tree shutdown, logger table, code and
native roster retain domain lifetime, ending at deliberate abort. Unexpected
allocation or unsupported NIF/port behavior still terminates without retry or
claims of completed cleanup.

## Embedded OTP application lifecycle

Add `--workload application` for the application-controller capsule. It uses
small-memory/process-exit selection and requires the explicit
`embedded_application_config` manifest flag. Three OTP modules (`application`,
`application_master`, `application_controller`) are compiled from the pinned
29.1.2 sources with matching pinned headers. Only the controller is patched;
the other two are unmodified. The builder checks original Git blobs before
patching and records patched source and compiled-module SHA-256 identities.
The capsule also embeds pinned upstream `proplists` for environment options.

The controller's new `start_embedded(BootstrapSpec, Config)` entry retains an
explicit config source in its own process dictionary, then uses the existing
initialization, config validation, ETS and gen_server loop. Its embedded source
supplies config terms and no init command-line arguments. Ordinary `start/1`
continues using the original init/config-file path. No replacement application
master, callback implementation or application table is synthesized.

The signed probe supplies a metadata-only `knytos_runtime` bootstrap descriptor
which is loaded, never started. It neither names nor impersonates a running
kernel application. The demo declares no application dependencies; its code
is already authenticated and preloaded. This demonstrates application APIs
without claiming `erl_start`, kernel/stdlib services, normal release scripts,
code-server discovery or filesystem-backed `.app` loading. The configuration
is a term inside the signed capsule; arbitrary launch-config decoding into
application configuration is separate integration work.

The real `application:load/start/stop/unload` APIs run a supervisor and counter
twice. Static initial state 10 is overridden by embedded config 41; a runtime
`application:set_env` changes it to 73 for the next start. Each cycle performs
100 increments and checks final states 5091 and 5123. The application and
worker verify application identity and contextual `get_env/1` through the
actual application master/group leader.

Each cycle requires `start/2`, `prep_stop/1`, worker `terminate/2`, and `stop/1`,
with the worker live at prep_stop and both registered names gone at stop.
Monitors cover worker, supervisor and master; the worker's pending timer must
be cancelled. Two controller exit reports traverse the actual logger backend
to the dedicated handler. Duplicate load/start, stop-when-stopped, environment
removal and unload queries are checked. Ten distinct process-local cleanup
records are required. The controller, logger table, code and native cohort
remain alive through final `halt(abort)`.

Success prints `{knytos_beam_application,2,100,callbacks_pass}`. The runner
records cycle/callback, counter, timer, logger and local-cleanup observations.
Application-master cleanup of arbitrary stray group members, invalid embedded
config, permanent-application failure policy and full VM shutdown remain open.

## Actual init and embedded boot script

Add `--workload init` to compile the pinned upstream `init` source and apply
`otp-29.1.2-init-probe.patch`. Application, master and controller sources are
compiled with matching pinned headers; all three are unmodified in this
selection. The preceding application-config patch is not applied. The builder
records source/blob/module identities for the selected providers.

`init:boot_embedded(BootArgs, Script, Observer)` retains the supplied script
and observer, then enters upstream `boot/1`. It uses real registration,
argument parsing, on-load-handler creation, boot-worker spawning, boot loop,
script evaluation and startup notifications. Only script acquisition changes:
the native worker takes the authenticated term instead of starting the file
loader and reading a boot file. Both file and embedded preparation feed the
same extracted `finish_boot` tail. Ordinary `boot/1` keeps the file-loader path.
The script and arguments are terms in the signed probe module, not a new
external unauthenticated input or general launch-config decoder.

The script uses upstream `preLoaded`, `kernelProcess`, `apply` and `progress`
instructions. Its `kernelProcess` starts the unmodified controller with
ordinary `start/1`; controller configuration/argument queries now reach the
actual init process. Init links and acknowledges the controller before the
boot worker relinquishes its link. The existing metadata-only bootstrap
descriptor remains loaded but never started; no kernel application is faked.

The probe verifies real user/plain argument queries, script ID, startup
subscription and the `{starting,starting}` to `{started,started}` transition.
A handshake holds the real boot worker alive while its monitor is installed;
normal exit is observed before checking completed status. The actual empty
on-load handler runs and exits through its monitor protocol. The script starts
the supervised demo through standard application APIs. After 100 increments,
state must be 5091; all application shutdown callbacks, timer cancellation,
controller exit logging and unload must complete. Init and controller remain
alive. Seven distinct process-local cleanup records are required.

Success prints `{knytos_beam_init,init_script,5091,boot_pass}`. The init manifest
must explicitly select embedded script and disable the application-controller
config override, in addition to selecting process-exit/small-memory support.
Missing or conflicting selections reject before campaign creation.

This is a minimal native init script, not complete `erl_start` or kernel/stdlib
application boot. File-loader/code-server paths, nonempty on-load callbacks,
other boot/CLI options, user I/O and init stop/restart remain unqualified in this
component. Service on-load callbacks are qualified [separately](#nonempty-module-on-load-callbacks).
Native workers still end at deliberate whole-domain abort rather than joins.

## Native OTP logger service and independent sinks

Add `--workload logger` to start the actual upstream `logger_server`. This
selection embeds pinned upstream logger server/simple-handler/proxy/overload/
filter/formatter modules, `code` and `queue` with the existing support set.
No OTP source patch or replacement logger server is added. The small-memory
and process-exit selections still apply; the manifest must explicitly enable
`logger_service`, and missing selections reject before campaign creation.

The server owns the named logger ETS table. The probe observes the real
bootstrap simple handler, removes it through `logger:remove_handler`, and
confirms its normal exit before submitting events. Standard console formatting
and simple-handler replay are separate from this test. All subsequent setup
uses public `logger` APIs for primary level, handler creation/configuration,
lookup, process metadata and removal.

Three custom handlers forward complete events to three independently monitored
Erlang sink processes. Alpha/beta handlers filter on `log_id`; the combined
handler receives both and renders every event to the common console. Events
retain originating producer PID, `stream_owner`, log ID and domain metadata.
Each phase creates two producers, then confirms their normal exit before
teardown. Async configuration callbacks retain the configured observer/recipient
PIDs through their public API replies; no caller is reconstructed from a name.

Forty first-phase events yield alpha=20, beta=20 and combined=40. An invalid
level update must reject while preserving alpha's previous level. A valid
change to error level suppresses alpha's ten second-phase info events only in
that dedicated sink: beta=10 and combined=20 still arrive. The 60 console
records must have unique producer/ID/sequence tuples, four producers and
30 events for each ID. The probe independently checks all 110 sink deliveries.

After removal callbacks finish, sinks stop and their monitors complete. The
logger server stops normally; its registered name and owned ETS table must be
gone. Seventeen process-local cleanup records are required. Code, persistent
logger metadata and the native cohort retain domain lifetime through explicit
abort. Success prints `{knytos_beam_logger,60,20,30,routing_pass}`.

This qualifies a finite public logger configuration/routing lifecycle in one
VM/ASID. File/network sinks, a running logger proxy and overload pressure,
standard formatter output, cross-ASID delivery, broader failure handling and
full kernel/VM shutdown remain open. The kernel's minimal mode still requires
code/file/console services; this real logger service is one prerequisite.

## Actual code server and immutable module image

Add `--workload code` to select the embedded-image capsule. Its manifest requires
`embedded_code_image: true`, `embedded_init_script: true`, process-exit and
small-memory selections, and no embedded application-controller patch. The
builder verifies pinned upstream `code`, `code_server`, filename and support
BEAM blobs. It compiles the pinned actual primitive-loader source with an
explicit image backend and uses the existing init-script acquisition patch.
The code server and public code API module are unmodified.

Two separately compiled payload modules are bytes in an authenticated image
module, not C preloads. Their source and BEAM hashes and the generated image
source/BEAM identities are recorded. The image is covered by the signed ELF;
the Erlang loader does not perform an independent signature check. Public
`code:load_binary/3` remains an in-VM code API, not an external authentication
boundary. Future externally supplied module bytes still require admission.

`erl_prim_loader:start_embedded/1` accepts at most 64 immutable file entries and
1 MiB of logical content, with canonical absolute ASCII names of at most 256
characters. It rejects dot/traversal components, empty components, nonbinary
content and file/directory collisions before publishing a process. Metadata and
directory listings derive from those entries, with a fixed logical epoch and
read-only access. No host files, object-store lookup, network fallback, writable
files, archives or Unix ports are supplied. The ordinary efile/inet selection
remains separate and is not qualified by this workload.

The image backend reuses the upstream request protocol, main receive loop and
batch-module helper. It waits indefinitely for requests rather than timer
polling. This capsule exercises path setup, get/read, directory listing and
missing/traversal rejection. It does not qualify every backend request, cache
mode or stop path. Oversize and excessive-entry controls share a small binary
so that image admission is tested without first exhausting the native heap.

The real init boot loop starts `code_server:start_link([Root,embedded])` through
its kernelProcess command. The observer subscribes before releasing the real
boot worker, then confirms startup, its normal exit, the init-to-server link
and the server's ownership of its named ETS table. This direct start does not
exercise `code:start_link/0`'s larger prerequisite-loading wrapper or start the
kernel application.

Public `code` APIs confirm embedded mode, the image code path, preloaded-module
identity, an unloaded module's location, missing-module rejection and embedded
`ensure_loaded` refusal. `code:load_file/1` reads the first payload through the
actual code server and primitive loader; `code:load_binary/3` installs the
second. Both execute the real prepare/finish-loading BIFs and code publication.
Thirty-two monitored workers, in eight groups of four, call both modules,
producing checked totals 11440 and 752. The host independently verifies each worker's numeric result.

A two-second fixture watchdog bounds startup observation and code execution;
normal completion stops and monitors it. The 35 process-local cleanup records
cover 32 workers, the boot worker, empty on-load handler and watchdog. Init,
loader, code server, its ETS/name metadata, loaded code and native participants
retain domain lifetime through explicit abort. No module purge, nonempty on-load
callback, server stop, native join or physical release is qualified. Full
kernel/stdlib startup, filesystem-backed acquisition and orderly VM shutdown
remain open.

## Headless standard I/O to structured logs

Add `--workload io` to select native log I/O. Its manifest requires
`native_log_io: true`, process-exit and small-memory selections. Knytos supplies
no interactive terminal or stdin producer. The compatibility names route text:
`stdout` becomes INFO `erts.stdout`, and `stderr` becomes ERROR `erts.stderr`.
The kernel still supplies LP/ASID identity. The IDs are stream metadata, not
Erlang producer identity, storage paths or authority.

The native entry added to upstream `standard_error` starts two output services
through real `supervisor_bridge`/`gen_server` processes. The stdout instance
registers `user` and serves as the program's group leader; its children inherit
that group leader. The stderr instance registers `standard_error`. Both use the
actual OTP I/O request loop, character conversion, callback formatting, replies
and option validation. Input requests, geometry and terminal newline-mode
activation return `enotsup`. Invalid option updates preserve the previous state.
The ordinary prim_tty entry remains separate and unqualified by this workload.

`knytos_erts_io` validates and prepares each put-chars request before emission. It
accepts at most 4096 encoded bytes, converts the selected Unicode/Latin-1 input
to Unicode, splits newlines into log records, and escapes backslashes, controls
and Unicode line separators. Long lines split into UTF-8-safe bodies of at most
128 bytes, leaving room for the structured header without truncation. An empty
write emits no records; an empty line emits an empty record. Record boundaries
follow each request and its framing; no partial-line buffer joins separate
writes. Compound I/O batches retain upstream sequential behavior: earlier
subrequests can already be logged when a later one fails. This is a logging
policy, not a byte-preserving file or terminal stream.

Only this capsule changes `erlang:display_string/2`'s native implementation to
call `knytos_log_event`. It selects the route from the Erlang stream atom rather
than the C `FILE *`: the existing C compatibility layer intentionally aliases
stdout/stderr to one console object. The primitive rejects bodies over 128 bytes
and relies on checked UTF-8/control validation. A successful I/O reply means the
native logging call consumed the bytes, not that a remote reader received them
or a file persisted them. An unexpected later write failure can follow earlier
records from the same request; no automatic replay is supplied.

The probe verifies four completed producers and 40 formatted records on each
route, plus Unicode/Latin-1 output, escaped controls and a 300-byte write split
128/128/44. Exactly 45 INFO stdout and 41 ERROR stderr records appear. Malformed
Unicode, oversized output and input/geometry/terminal requests reject. All
producer requests finish before group-leader restoration and bridge teardown.
The upstream bridge terminates each output process with `kill`; monitors confirm
two killed output processes and two normal bridges, alongside four normal
producers. Eight local cleanup records cover that finite path.

No new stdin device, descriptor namespace, terminal NIF, shell, file/network sink
or retained logging subscription exists. Formatting qualification covers the
tested integer/newline forms; term pretty-printing and the full format/error
callback dialect remain open. Native participants and the root VM
remain owned through explicit abort. The kernel profile below now selects this
headless backend and wires its group leader; general I/O failure recovery and VM
shutdown remain open.

## Read-only release-image file services

Add `--workload file` for actual upstream `file_server` and `file_io_server`.
The manifest requires `readonly_file_image: true`, embedded init, process exit
and small memory; embedded application configuration must be false. The native
adapter replaces primitive file acquisition while retaining public `file` API
dispatch and the upstream file-I/O request, buffering and owner-monitor loop.
This capsule starts the file server after init reaches started status; it does
not yet wire it into a complete kernel supervision tree.

The existing bounded primitive-loader image supplies signed bytes: a 1024-byte
binary, a release configuration file and a compiled BEAM file. Its canonical
absolute ASCII paths retain the image's 64-file, 1 MiB and 256-byte path limits.
Directories and metadata derive from that immutable map. Read/list/info and
virtual cwd `/` work; missing files, traversal, directory reads and listing a
regular file reject explicitly. There is no host filesystem or Unix descriptor
namespace. Writes return `erofs`; cwd changes, links, nondefault metadata options
and unsupported operations return `enotsup`.

`knytos_erts_file` captures bytes and metadata atomically from the exact monitored
loader process. Each successful open publishes a descriptor with a fresh token,
one cursor process and its monitor, after that cursor is ready. The cursor
monitors its exact opener. Normal file handles retain the upstream file-I/O
process; that process owns its cursor and monitors its client. Raw descriptors
accept operations only from their opener. These are Erlang API ownership rules
inside one trusted VM, not isolation between mutually untrusted Erlang processes.

Read, position, scalar positional read and handle metadata use correlated
requests. Positional reads preserve the cursor; rejected seeks preserve its
position. Close waits for the exact cursor's terminal monitor before success;
closed handles reject without replay. Owner death terminates the cursor,
including the nested file-I/O/cursor graph. No operation uses polling. A missing
or lost image provider returns `enodev` for new requests; an already-open cursor
retains its immutable snapshot and remains readable. No name-based retry occurs.

The probe exercises binary and text handles, `io:get_line(FilePid)` over image
bytes, raw cursor ownership, EOF, seek/pread, explicit close, owner death,
read-only failures and provider loss. Reading a named file introduces no stdin
producer or interactive console. Twenty unique local cleanup records cover the
finite scenario, with exact monitor checks. They do not prove native thread
join, final process refcount release or physical-frame retirement. The root VM,
code and native cohort retain domain lifetime through explicit abort. Writable
storage, general file/encoding/error coverage, complete kernel boot and ordered
VM shutdown remain open.

## Native minimal kernel application

Add `--workload kernel` and run with the trusted
[ERTS kernel campaign](../../crates/catten/src/resource_policy/erts_kernel.rs).
It selects a 16 MiB cold heap and per-domain heap backing ceiling in the reserved
extended window. Default and ordinary deployment-campaign limits remain unchanged.
Current runtimes honor the launch header's heap base; historical SDK capsules
must use the legacy heap layout. Frames still commit on demand with their
original generation, principal and aggregate RAM admission.

The builder refreshes the C runtime through its normal service-worker build,
checks that its public header and C bridge match the qualified SDK byte for byte,
and captures the archive and complete runtime-source identities. It leaves the
qualified export untouched. The larger ELF starts at `0x900000`, with distinct
RX/R/RW segments and unchanged loader W^X, signature and reserved-range checks.
Native aligned allocation now retains exact requested bytes without C11 rounding
or an alignment-sized metadata prefix. A real shared long-lived allocator uses
16 KiB carriers; thread specialization, tagging, migration and fixed pools remain
disabled by the existing native guards.

Actual init executes a signed embedded script, starts the image loader, logger
server and unmodified application controller as kernel processes, and invokes
`application:start_boot(kernel,permanent)` using the pinned full kernel application
specification. The actual kernel supervisor's minimal branch retains all ten
child specifications: code, stderr, files, on-load, signal manager, user, logger
supervision, configuration, reference counts and safe supervision. Nine essential
children remain live; the empty on-load helper completes normally. The real
`code:start_link/0` wrapper and its prerequisites execute, alongside both logger
supervisor children, the internal signal handler and native file-I/O loops.

Native child entries select the tested stdout/stderr log bridges. There is no
command shell, interactive stdin or Unix signal producer. Optional Unix peer/user
selection and terminal request tracing reject explicitly. The native trace-ready
guard remains; this isolated profile permits the actual upstream internal-PID
system-logger registration used by `logger_proxy`.

Kernel startup uses primary log level `none`; bounded native boot diagnostics
remain available. Once started, the probe enables warning level and verifies the
stateless native default handler. Its published fixed formatter uses depth 20,
multiline framing and an explicit time offset, without legacy error_logger defaults
or regex newline folding. Unsupported formatter replacement rejects and preserves
configuration. OTP events use native severity and log ID `erts.otp`; the original
OTP level also remains in the formatted body. The handler's `config.log_id`
selects a checked diagnostic namespace. See [native event routing](#native-otp-event-routing).

The probe confirms all kernel children, the proxy's system-logger PID, public
file reads/close, loading a previously unloaded module through public code APIs,
stdout, stderr, logger warning/error and asynchronous proxy delivery. A correlated
proxy query confirms processing before termination. The host requires exactly
one stdout, one stderr, two WARN `erts.otp` and one ERROR `erts.otp` records,
no removed handler, both phases, eleven
unique local cleanup PIDs, the exact verdict and same-ASID ERTS/kernel abort.
Code, immutable image, controllers, live supervision trees and native participants
retain domain lifetime. No kernel application stop or native worker join is claimed.

The [kernel report](../reports/milestones/2026-12-05-erts-kernel-boot.md) preserves
preceding failures and passing qualification. Startup rollback with logging enabled
previously faulted in the native signal-queue path; its causal mechanism remains
unresolved. Quiet startup and successful boot do not qualify that failure path.
Full kernel/stdlib/release startup, general report/formatter behavior, process/GC
failure cleanup and coordinated native shutdown remain open.

## Headless application release

Select `--workload release` with the same trusted ERTS kernel policy for actual
kernel + stdlib + supervised application boot. It uses the minimal kernel branch,
not full `erl_start` release startup. The image adds the pinned kernel/stdlib
application resources and the demo's `.app` and two compiled modules. The normal
controller reads `.app` files through code/primitive-loader APIs and runs the
upstream encoding, scanner and term parser. The actual error handler autoloads
the demo modules from image paths; they are not preloaded.

The embedded init script checks that demo startup rejects before stdlib starts,
without publishing a master, supervisor, worker or module. It then loads/starts
stdlib and starts the demo. Two application cycles perform 200 calls, contextual
environment checks, ordered prep_stop/worker-terminate/stop callbacks and exact
master/supervisor/worker terminal monitors. Exited workers' timers are cancelled.
Unload clears environment; reloading the same image resource restores its default.
An absent `.app` returns an ordinary error without a master or loaded entry.

The host requires both cycle markers, seven exact output/logger records and
21 unique process-local cleanup records, plus the same-ASID verdict/terminal
abort. The live kernel/stdlib, code, controllers, image and native cohort retain
domain lifetime. This supplies no native join or physical-release receipt.
Startup-rollback failure cleanup remains unqualified, including the earlier
signal-queue incident. No new native backend or Unix input source is added.

The [manual chapter](../manual-v2/chapters/23-erlang-applications.tex) describes
source/resource preparation, host compilation, native prerequisites, image
building, signed development deployment and log inspection. The builder currently
selects a fixed example, with no arbitrary application-directory or rebar release
import. Full release boot, a general packager and persistent-service lifecycle
remain open. See the [release results](../reports/milestones/2026-12-05-erts-release-application.md).

## Native OTP event routing

The native `knytos_erts_logger` handler emits OTP events directly through the
checked C structured-logging API. Its default ID is `erts.otp`. Set a handler's
`config` to `#{log_id => <<"myapp.orders">>}` to choose another namespace.
IDs are 1..48 ASCII letters/digits/dots/underscores/hyphens, beginning with a
letter/digit; they supply diagnostic metadata, never file paths or authority.
Unknown handler-specific options and invalid IDs reject before configuration
publication. The fixed native formatter remains enforced.

| OTP level | Knytos severity |
| --- | --- |
| emergency, alert, critical | FATAL |
| error | ERROR |
| warning | WARN |
| notice, info | INFO |
| debug | DEBUG |

The original OTP level stays in the formatted body, distinguishing levels that
share a native severity. FATAL is a diagnostic level, not a VM termination
request. Stdout/stderr retain their independent INFO `erts.stdout` / ERROR
`erts.stderr` compatibility routes. All accepted records still reach the common
console with the kernel-supplied ASID/LP/timestamp. Configuring several handlers
can deliberately duplicate an event into aggregate and filtered namespaces.

Use public OTP logger levels and filters to select streams. OTP's default
handler filters custom domains; an explicit aggregate uses `filters => []` and
`filter_default => log`. Keep a filtered handler's `filter_default => stop` and
install `logger_filters:domain/2` for its selected domain. Updating/removing a
handler follows the actual logger server's normal API and validation path.

The experimental native `erlang:display_string/2` backend accepts the internal
selector `{knytos_log,Severity,IdBinary}` in addition to stdout/stderr. Severity
uses the C API's integers 1..6. It copies at most 48 ID bytes into stack storage,
retains body borrows through one synchronous C call and rejects malformed
selectors, IDs, non-byte binaries, UTF-8/control violations and bodies over 128
bytes without emission. No descriptor, syscall register ABI or new capability
owner is introduced. Application code should use `logger`, which handles
severity conversion and the shared 4096-byte input/128-byte escaped framing.
Acceptance supplies neither remote delivery nor durability, and partial output
failure permits no replay of a previously accepted prefix.

The [native logger service](../../ports/erts/tests/native_logger_service.erl)
is packaged through the normal service builder. Four producers exercise all
eight OTP levels, two domain-filtered namespaces and an explicit aggregate,
live ID changes, rejected updates and removal. The
[exact-record checker](../../ports/erts/tests/check-native-logger.py) verifies
severity, ID, body, count and launched ASID, including escaped controls,
Unicode framing, unaligned binary IDs and lower/upper ID-length bounds. Read
[the qualification report](../reports/milestones/2026-12-06-erts-native-logger.md)
for results and preceding failed controls. File/network sinks, retained log
capture, subscriptions, overload/failure recovery and per-Erlang-PID routing
remain separate work.

## Packaged persistent service

`--workload service --application-dir EBIN` packages a precompiled root application
without editing the builder or writing a probe. Repeat `--dependency-dir EBIN`
for its supplied dependencies. The bundle admits 1..8 applications, at most
48 files and 900 KiB in total. Each directory must contain one `.app` resource
(at most 64 KiB) and at least one matching BEAM module. Each application must
declare kernel and stdlib plus any supplied dependencies. The service root must
have a callback; dependencies may be library-only applications with omitted or
empty `mod` and no registered names.
Missing, duplicate, cyclic and unreachable applications reject. Filenames,
versions, duplicate resource keys, module sets/identities and callback exports
are checked. Module and registered-name collisions across the bundle reject;
OTP modules and runtime prefixes cannot be shadowed. Included
applications and start phases reject. Each bounded regular input is captured
once; host validation, guest embedding and hashes use that copy. The host validator
parses metadata and BEAM exports without executing application callbacks.

The output retains the captured `application-inputs` and per-file identities
under `packaged_application.applications` in dependency startup order in its
manifest. Each application has an explicit `callback` string or JSON null for a
library; the generated guest metadata uses `{callback,Module}` or `library`.
Input directories are keyed by application name in `application-inputs`.
The host helper writes a standard `.rel` from the validated startup order and
uses pinned, unmodified OTP `systools_make`/`systools_lib` sources to produce
`start.script` and
`/capsule/releases/1/start.boot`, embedded alongside the supplied files in the
signed image. `service_boot_image` records its path, generated/embedded byte
counts and hashes, `.rel`/`.script` hashes, `generator: otp_systools_make` and any
explicit negative control. `boot_tools` pins the consumed source/header bytes;
the generated boot commands are not rewritten. OTP release metadata validation
follows the bundle validator; nonstandard `.app` resources may reject there.
The shared native init
patch still selects `embedded_init_script: true`; this service field identifies
the actual boot-file source, rather than a runtime-injected script tuple.

Service images also preload the pinned upstream code purger, literal collector,
dirty-signal handler and trace cleaner modules. Before schedulers execute, the
native entry calls the same factored system-process startup sequence as
`erl_start`: six managed system processes with upstream priorities, off-heap
mailboxes, system-process flags and retained `Process` references. Three of the
six run the dirty-signal handler at normal/high/max priorities. These are Erlang
processes, not additional native participants; the fixed native cohort is
unchanged. `native_system_processes: true` identifies this service entry, and
the runner requires six exact, distinct publication records. Registered `init`
is now the first system process, created through upstream
`erl_first_process_otp` with the fixed signed-image boot arguments. It is also
`erts_init_process_id` and the parent of the six system processes, published
before the cohort starts. Real `erl_init:start/2` performs the statically linked
`zlib`, `erl_tracer` and `prim_buffer` on-load calls, then enters `init:boot/1`.
The image adapter prepares a separate linked startup observer and immutable
file map. Before continuing, init registers its name and waits for that
observer's ready handshake. The observer checks init's initial call, subscribes
to started status and retains init/application-master monitors. The native
`erl_init` variant omits the Unix `prim_file` NIF; signed-image file services
remain the selected provider.
No socket NIF is preloaded. This still does not select full `erl_start` or every
upstream VM constructor/argument path.

`erl_init_entry: true`, `init_is_first_process: true` and the exact `static_nifs`
list identify this entry. The runner requires the native first-process PID to
match the managed registered-init observation, with a distinct observer PID,
as well as the static-init and observer-started records before readiness. Only
the three
signed, linked builtin providers can enter NIF initialization. Nonstatic callers
receive `{error,{load_failed,...}}` before the disabled dynamic-loader backend.
The host validator reserves the new builtin module names against application
shadowing. No user-supplied native library, Unix file provider or dynamic driver
is enabled. See the [init-root checkpoint](../reports/milestones/2026-12-06-erts-init-root.md).

Native `init:boot/1` selects the immutable primitive-loader backend before
entering the upstream `do_boot` path. Normal root/bindir/boot argument handling,
`get_boot`, ETF decoding, script ID/name publication and script evaluation run.
The image mode obtains its logical cwd through that backend; it does not call
a Unix primitive file provider. The observer subscribes to init startup and
handles both a pending notification and an already-started reply before waiting.
OTP's public started notification can describe script progress while internal
status is still `starting`. The service additionally waits for an episode-token
completion message from init's exact normal boot-worker exit branch. Only then
does it verify `{started,started}`, the expected script identity and absolute
boot path before publishing readiness. `init_completion_notification: true`
identifies this required service entry; the runner records the boot-worker PID.
No status polling or deadline reset is used. A missing/malformed `.boot` cannot select
the separate injected-script path used by earlier component probes. Standard
`$ROOT` paths resolve to `/capsule`. The mandatory early module list includes
the additional pinned `erl_eval`, `erl_lint`, `error_logger` and `heart` preloads.
The script's `kernel_load_completed` switches subsequent application module
loads to demand loading under minimal mode; its full module lists do not imply
that every listed library or preloaded module is implemented. No `-heart` flag
is supplied, so upstream heart startup returns `ignore` without a Unix process.

Actual init starts the minimal kernel, stdlib and supplied applications in that
order; shared transitive dependencies start once. Callbacks autoload from their
versioned image paths. A 1..60000 ms boot watchdog (default 5000) covers this
Erlang boot sequence after native construction/preloading and permitted static
NIF initialization, then ends normally. Its original deadline is captured before
image-map preparation and observer publication; the handshake does not restart
it or claim native timer registration/completion.
One monotonic deadline spans the boot checks and watchdog preparation;
readiness rechecks that deadline before stopping the watchdog. Every supplied
application must be running. Active applications require a live master and their
expected callback path; libraries require no master and an empty OTP `mod` key.
Library modules remain lazy-loaded. The observer blocks on exact
init and all supplied application-master terminal monitors. Normal execution stays
running; timeout or critical-process death diagnoses and aborts the domain.
The host release tooling parses the captured `.app` files; the standard script
loads their application specifications into the normal controller and starts supplied
applications with temporary type. In service builds, the native adaptation of
`application:start_boot/2` emits the application, start phase and exact returned
error synchronously before terminal abort. It does not depend on an asynchronous
logger report reaching a sink before abort. The service observer additionally
rejects a missing running application as `{application_not_running,App}` before
readiness. Ordinary `application:start/1,2` behavior is unchanged.
It supplies no periodic polling or cooperative lifecycle acknowledgement.
The minimal kernel selection and reviewed library subset remain in effect.
The kernel specification selects warning-level native logging from startup.
Full `erl_start` boot and arbitrary external rebar release import
remain open. See the
[standard-script checkpoint](../reports/milestones/2026-12-06-erts-systools-boot.md).

Service builds retain `beam-boot.debug.elf` with symbols and deploy
`beam-boot.elf`, linked with `--strip-all`. The builder verifies exact equality
of every PT_LOAD tuple and loaded byte between them; `diagnostic_elf` records
the diagnostic file's identity and size. The deployment image must still pass
the ordinary ELF checks and 4-MiB artifact admission limit. Stripping removes
nonloaded symbol metadata; it does not lower runtime memory requirements.

The runner accepts repeated `--erts-service-env NAME=VALUE` signed environment
entries and `--erts-service-record BODY` ASID-correlated expected records.
Default service qualification uses its own signed replacement control: both versions
remain in the content-addressed image cache; a new descriptor generation replaces
the zero-grace service with a separately signed C successor under the same
principal. The exact kernel retirement receipt must precede successor publication
and report `acknowledged=false forced=true`. No native VM terminal failure may
precede that replacement. A successful C successor and the full campaign's
survivor qualify that finite idle-service retirement, not native joins, orderly
application stop, active-I/O cleanup or sustained service operation.

The separate [shutdown fixtures](erts-lifecycle.md) use two seconds of grace
for the idle `stop_service` package. The `--stop-probe` control requires
application callbacks before forced retirement. The `--join-probe` build
requires all six exact joins, idle pollset closure, C cleanup and acknowledged
retirement without force before the successor. The `--busy-join-probe`
variant additionally requires two active supervised children, matching final
batch counts and cancellation of a pending native timer. The separate
`--partial-boot-probe` triggers replacement on application callback entry and
requires a terminal abort before readiness without acknowledgement.
`--stalled-stop-probe` instead waits for readiness, then requires entry into
`prep_stop/1` and forced retirement without acknowledgement. For idle, busy and
stalled shutdown images, the runner's
`--erts-node-shutdown` option requests [whole-node shutdown](erts-lifecycle.md#signed-node-shutdown)
after service readiness. It verifies node retirement through guest power-off.
For idle and busy images, `--erts-short-node-phase` additionally requires
the OTP dispatch deadline to equal the agent's shorter phase deadline.
The separate `--overlap-stop-probe` image requires a signed replacement
followed by node shutdown while `prep_stop/1` is active. It requires a
single stop dispatch. Before worker joins, the new request and the effective
runtime deadline must both equal the earlier absolute deadline. The default
uses the earlier node deadline. `--erts-retain-deadline` instead gives the
replacement the earlier deadline.
The isolated [RPC replacement test](erts-lifecycle.md#replacement-with-an-accepted-native-call)
adds a seventh native worker for a moved-payload call. With
`--erts-late-reply` the replacement checks rejection of the old reply and
a fresh call on the same connection. The separate `--rpc-node-probe`
requires [node shutdown with an accepted call](erts-lifecycle.md#node-shutdown-with-an-accepted-call)
and cooperative retirement of both endpoints. `--rpc-client-node-probe`
requires local client cancellation while the server retains the held token,
followed by rejection of a late reply before server retirement. General service
shutdown remains open.

The [counter source](../../ports/erts/examples/counter/src/counter_service.erl),
[manual chapter](../manual-v2/chapters/23-erlang-applications.tex) and
[packaging report](../reports/milestones/2026-12-05-erts-service-package.md)
record the original single-application checkpoint. The
[counter client](../../ports/erts/examples/counter-client/src/counter_client.erl)
adds a separately packaged dependency example. Supply the complete dependency
closure explicitly; this does not fetch packages or import a rebar release.
The [dependency-bundle report](../reports/milestones/2026-12-06-erts-service-dependencies.md)
records native execution of both applications and the host graph controls.
The [library-only dependency example](../../ports/erts/examples/library-client/src/library_client.erl)
checks that its dependency is running without a master, autoloads a pure library
module and makes 100 server calls. See the
[library checkpoint](../reports/milestones/2026-12-06-erts-library-dependencies.md).
Broader OTP dependencies and the native orderly shutdown bridge remain open.
The previous rollback signal-queue fault stays open.

## Two normal schedulers

For service images, `--normal-schedulers 2` selects a fixed experimental
configuration with two normal schedulers. The default is one. The second
scheduler is published through the existing ethread roster with explicit native
LP0 placement; the first remains on LP1. Other native workers remain on LP1,
while startup retains the sole CQ-zero reactor. This is native placement over
the existing pinned-thread API, not full ERTS CPU-topology discovery/binding.

The two-scheduler build adjusts the canonical `-S2:2` profile, guarded allocator
and scheduling constructors, managed progress count (five), reader/counter groups
(two), and counter slots (three) together. The common constructors still perform
actual allocation/initialization and retain accepted state through terminal
failure. One dirty CPU and one dirty I/O scheduler remain selected. Shared
allocator locking stays enabled; no global allocator guard is removed.

Capacity has three separate bounds:

| Setting | Current control |
| --- | --- |
| Normal ERTS schedulers | Build option: 1 or 2; 2 is service-only |
| Admitted native threads | Signed deployment thread limit; qualification uses 8 |
| Runtime participant capacity | Compile-time roster/private-CQ/TSD/waiter contract: 8 including startup |

This roster uses seven participants: two normal, two dirty, auxiliary, dispatcher
and startup/poller. Erlang process count is independent. Increasing capacity
beyond eight requires coordinated kernel/runtime queue and storage changes plus
a wider synchronization waiter bitmap; the current bitmap has one byte. A
manifest, environment variable or higher thread limit cannot enlarge it.

**Four normal schedulers are currently unsupported**, including on a machine
or guest with four logical processors. With the existing five other roles
(dirty CPU, dirty I/O, auxiliary, dispatcher and startup/poller), four normal
schedulers would require nine participants, exceeding the eight-slot bound.
The builder accepts only one or two normal schedulers; unused participant
capacity does not enable another scheduler profile. Additional logical
processors do not automatically receive normal BEAM schedulers.

Expansion is [optional follow-up work when needed](../plans/erlang-m5-worker-capacity.md#optional-expansion-beyond-two-normal-schedulers),
not an additional M5 acceptance gate. The preferred flow is hardware discovery
to effective node configuration to each VM's initial admitted profile; that
profile stays fixed for the VM lifetime. The checklist covers participant arrays,
waiter bitmaps, queues, signed admission, heap/stack/metadata budgets, scheduler
initialization/placement and native qualification. This bound belongs to the
current port profile;
it is not an inherent two-core limit in Knytos.

The [SMP service](../../ports/erts/tests/smp_service.erl) runs two processes on
explicit normal schedulers, exchanges 2,000 map/binary messages, checks two
500500 checksums and forces GC on each lane. Both then remain live. A test-only
`system_info(knytos_scheduler_marker)` branch in this experimental profile emits
its actual normal scheduler number synchronously, so the kernel's LP prefix
provides the placement observation. The source checks the actual current
scheduler against the process scheduler. `display_string/2` executes on the
dirty CPU scheduler and supplies no normal-scheduler LP proof.

The [checker](../../ports/erts/tests/check-two-schedulers.py) requires exactly one
normal scheduler 1/LP1 and scheduler 2/LP0 marker for the launched ASID, both lane
results and the usual forced-retirement receipt. It rejects altered/shared LP,
missing/duplicate markers and an altered checksum. This qualifies bounded
cross-scheduler execution, not a scaling benchmark, arbitrary scheduler counts,
unbound balancing, sustained GC/allocator pressure or coordinated VM shutdown.
See [the checkpoint report](../reports/milestones/2026-12-06-erts-two-schedulers.md).

## Shared ETS and managed table ownership

The [ETS service](../../ports/erts/tests/ets_service.erl) qualifies a bounded
shared-state workload through the existing service packager. Compile the native
input with `erlc -DKNYTOS_ERTS_NATIVE +deterministic +no_debug_info +no_line_info`,
copy its [resource](../../ports/erts/tests/ets_service.app) to the same `ebin`
directory, and select `--normal-schedulers 2 --boot-timeout-ms 10000`.
The compile definition enables normal-context LP markers in this test module;
it changes no native runtime selection. The stock OTP reference compiles the
same body without that definition.

Two writer processes bound to normal schedulers 1 and 2 insert 2,000 distinct
128-byte binary rows and perform 2,000 atomic counter updates in one public set
with read/write concurrency enabled. The workload checks every row, total
1001000, exact size 2001 including the counter, and `select_count` result 2000.
Each writer performs ten explicit collections and owns a private table with a
16-KiB binary. Non-owner reads reject; exact normal terminal monitors precede
checks that both private tables disappeared.

A protected table transfers to its declared heir on its owner's normal exit.
A separate private table is explicitly given away and returned, with a handshake
keeping the recipient in control while former-owner read/write rejection is
checked. Data and exact owners are checked after each transfer. Every helper
wait consumes one original five-second workload deadline; the unchanged service
boot watchdog retains its separate ten-second budget.

The [checker](../../ports/erts/tests/check-ets-service.py) binds the run to its
build manifest, requires normal scheduler 1/LP1 and 2/LP0 observations, and
correlates four distinct managed PIDs with exactly one native process-local
cleanup record each before their role records and readiness. It rejects missing
cleanup/readiness, duplicate roles, an incorrect counter total, wrong PID
correlation and shared-LP markers. The one-normal-scheduler selection runs the
same semantics with both writers on scheduler 1 and no extra marker API calls.

The shared, inherited and returned tables remain owned by the live application
server until forced domain retirement. This adds no native joins, general table
destruction receipt, VM stop, allocation-failure qualification or sustained SMP
pressure claim. The earlier startup-rollback signal-queue incident remains open.
See the [ETS checkpoint](../reports/milestones/2026-12-06-erts-shared-ets.md).

### Nonempty module on-load callbacks

The signed `load_service` workload exercises real `code:load_file/1` and
code-server callback monitors. A held callback leaves exports unavailable;
returning `ok` publishes the module and its executable value. Returning the
atom `rejected` yields `{error,on_load_failure}` without loaded metadata or
callable exports. A second attempt begins only after the first terminal API
result and exact callback/loader monitors. Private callback ETS tables disappear
after callback exit. The ordinary upstream purger handles both successful
finalization and failed-code purge; accepted code/literal work remains owned by
the VM graph through retirement, without a physical-release claim.
Experimental old-code scans and literal-copy GC require both retained
coordinators; nonexperimental builds keep their terminal guards. The separate
pending-purge-lambda path remains guarded and unqualified.

The workload identifies all six live system processes by initial call,
priority and off-heap mailbox setting. Its verifier correlates those PIDs with
native publication and six callback/loader PIDs with native process-local
cleanup. The callback pause, monitor waits and retries share one original
five-second workload deadline. Callback exceptions, blocked-callback shutdown,
NIF initialization, replacement of an existing module and general purge/literal
pressure remain unqualified. See the
[system-process checkpoint](../reports/milestones/2026-12-06-erts-system-processes.md).

### Two code generations and soft purge

The signed `upgrade_service` workload qualifies bounded replacement through
ordinary OTP code APIs. `tests/build-upgrade-input.py` compiles the same target
source three times and embeds those BEAM binaries in a generated module; all
payloads are covered by the signed native image. The target is loaded only by
this workload. Its synthetic filenames are code-server metadata, not files that
are opened or authenticated independently.

Four monitored processes bind to the selected normal schedulers and keep local
old-code loops. After each atomic replacement, external calls see the new
version while existing loops still report their old version and state. A third
atomic load with both generation slots occupied returns `not_purged`, preserving
both running versions. `code:soft_purge/1` returns false while old code is in use,
without killing the processes. A remote tail call explicitly migrates each
process, preserving its state plus an independently checked increment. Exact
`check_process_code` results change from true to false before successful soft
purge. Two transitions exercise eight migrations; final worker exits precede
current-code deletion and the third successful soft purge. Invalid binary input
also rejects without changing the current version.

Old literal tuples/binaries remain in the service's process dictionary and
private ETS table. Their complete values are checked after purge and explicit GC.
Logical old-code absence and surviving values do not prove physical literal-area
release, allocator refunds or VM quiescence. The upstream purger/collector and
thread-progress protocol retain accepted work. No pending-purge fun calls, hard
purge, NIF unload, allocation failure, concurrent update clients, general release
handler or native shutdown is qualified. The original five-second workload
deadline spans both transitions and all worker receives; the independent boot
watchdog remains the terminal bound for synchronous startup operations.

```sh
python3 ports/erts/tests/build-upgrade-input.py --output /tmp/erts-upgrade-input
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --normal-schedulers 2 --boot-timeout-ms 10000 \
  --application-dir /tmp/erts-upgrade-input/ebin --output /tmp/erts-upgrade-build
```

Run the ordinary service qualification with the resulting ELF and exact record
`upgrade_service ready generations=3 workers=4 migrations=8 refused=2 purged=3 schedulers=2`,
then run `ports/erts/tests/check-upgrade-service.py RUN/result.json
--build-manifest BUILD/result.json`. The verifier checks ordered phases,
native/managed init identity, four distinct worker/native-cleanup correlations
and normal LP placement. Nine corrupted captures reject in the two-normal profile;
the default profile has eight controls and uses `schedulers=1`. All directories
must be new. The input builder also runs stock OTP references for both counts.

This is code replacement inside an already signed image. Network delivery,
per-update signature/authorization and anti-rollback policy, staged bundle
admission and `.appup`/`.relup` orchestration remain future work. Whole-domain
replacement still uses the separate forced-retirement policy. See the
[code-generation checkpoint](../reports/milestones/2026-12-06-erts-code-generations.md).

### Periodic UTC sample refresh

Service builds install `erts_clock_reactor.c` in the existing startup/poll
participant. Before schedulers start it acquires and publishes a fresh authorized
time-service sample. Subsequent refreshes run at the native check-I/O boundary,
where no ERTS locks are held. The poller's managed thread-progress participation
is marked waiting around the complete blocking query and restored afterward.
Scheduler BIFs and clock reads remain local and nonblocking. Native participant,
thread, stack and heap limits are unchanged.

The immutable qualified export supplies the maximum sample age. Service refresh
requires at least 4000 ms to accommodate the C ABI's one-second query budget;
its interval is one quarter of that age. The current 5000-ms policy therefore
refreshes every 1250 ms. Every native poll wait is capped against the next
absolute refresh deadline, including an otherwise indefinite application-idle
wait. A refresh-policy wake never expires the caller's original poll deadline;
unrelated wakes also preserve it. Ready native sources are observed again
through their existing owners after a query has used that same CQ.

A successful query supplies one copied, non-owning sample. Publication busy
retains that exact sample and original counter anchor, with at most four
publication attempts separated by interval/4. Reader-pin release currently has
no notification contract: this is bounded policy backoff, not readiness or a
replayed query. Other query/publication errors and exhausted attempts fence the
adapter terminally and abort the retained VM graph. Expiry remains enforced by
each clock getter; no limit, UTC value, drift, NTP age or uncertainty is reset
to hide old data. Query-side busy is terminal, distinct from unstarted local
publication admission. The existing Rust adapter owns connections, pending
calls, reply memory/mappings and cleanup; this helper owns only copied data.

`clock_reactor` records the required sample-age, refresh interval and four-attempt
policy in the service manifest. Structured `erts.time` records identify completed
publication sequences and attempt counts. The query can occupy the poller for
its existing one-second budget, so this is not a timer-latency guarantee.
Asynchronous refresh integration and sustained pressure remain follow-up.
The original per-read two-millisecond timer workload missed its 20-second budget
with refresh active; its failed capture and logger-handler removal remain
separate. Batched-read success does not explain that timing failure.

The completion-token path also qualifies managed dictionary GC: only internal
managed PIDs may enter the upstream relocation body; empty pseudo-processes and
nonexperimental builds retain their terminal guard. Three hundred added values
survive growth, explicit GC, enumeration and erase-all, followed by restoration
of the original dictionary. GC/allocation failure remains unqualified.

The `clock_refresh_service` qualification keeps the application idle for 6500 ms,
then four monitored workers check 12000 UTC reads in 100 batches, with 60-ms
managed receive timers and explicit GC, under the same original 20-second
workload deadline. Its service boot watchdog is 30000 ms. No assertion treats
UTC as monotonic. The verifier checks publication sequence continuity, the
unchanged age policy, progress across idle/active phases, four distinct worker
cleanup correlations and normal LP placement. The host policy harness checks
successful deadlines/roles, retained samples across busy publication, exhausted
admission, query busy/unavailability, rejected waits, expiry, scalar-clock/log
failure and overflow under UBSan. Native IPC failure/pressure, periodic UTC
correction accuracy and orderly shutdown remain unqualified. See the
[refresh checkpoint](../reports/milestones/2026-12-06-erts-clock-refresh.md).

### Bounded timer latency diagnostics

Service-only `--clock-diagnostics` sets `clock_diagnostics: true` in the build
manifest and appends `query_ns` to each existing clock-publication record.
It measures the entire successful C realtime-query call, including its owned
runtime adapter, between the policy's existing monotonic observations. It adds
no clock read, query, native participant or resource owner. The measured duration
stays with the exact prepared sample across publication backoff. A failed query
has no successful ending observation; reversed measurement clocks fence the
diagnostic adapter terminally. Default builds record `clock_diagnostics: false`
and retain the existing publication grammar and policy.

The separate `timer_latency_service` fixture retains four workers, 3,000 UTC
reads and two-millisecond receive waits per worker, a 6,500-ms idle phase and
the original 20,000-ms application deadline. Set the independent service boot
watchdog to 30,000 ms. It reports cumulative receive-wait microseconds, elapsed
worker time, minimum/maximum and histogram counts every 250 iterations; bucket
thresholds are 2, 4, 8, 16 and 32 ms. Two monotonic reads and integer accounting
per wait, checkpoint messages and parent logging perturb execution. Checkpoint
times describe the worker's observation, not the later delivery of its log.

Compile the fixture with the usual deterministic flags and
`-DKNYTOS_ERTS_NATIVE`, copy its `.app`, then build service mode with
`--clock-diagnostics --boot-timeout-ms 30000`. Add `--normal-schedulers 2`
for the second fixed profile. The exact expected record is
`timer_latency_service ready workers=4 reads=12000 wait_ms=2 schedulers=1`
(or `schedulers=2`). Run `ports/erts/tests/check-timer-latency.py RUN/result.json
--build-manifest BUILD/result.json --output CHECK.json` to check identities,
progress, histograms, query records, native cleanup and corrupted captures.
Stock reference logs use `--host-schedulers 1` or `2` instead of a manifest.

A timeout remains a failed native campaign. The analyzer rejects it by default;
explicit `--allow-timeout` permits inspection with `outcome: timeout` and
`campaign_outcome: failed`. Its pending summaries retain worker/monitor state
until terminal failure, and report lower bounds at the latest checkpoint. They
establish neither exact final iteration counts nor worker cancellation/release.
`other_us` covers all time outside measured receive windows, including UTC
reads, GC, scheduling and instrumentation; it is not CPU accounting.

Service-only `--wait-diagnostics` requires `--clock-diagnostics`. It links a
fresh event adapter ahead of the immutable SDK archive and records successful
ready/deadline event calls whose positive requested timeout is at most 10 ms.
Two additional monotonic reads bracket the C ABI call. A fixed 128-slot atomic
ring stops recording after 65,536 attempts; writers make one best-effort claim
without waiting or allocating. The startup/poller reports one window after each
clock publication, outside ERTS locks/progress participation. Reports separate
ready hints, deadline returns and unavailable samples; duration sums cover only
deadline returns. The manifest records these bounds. Add `--wait-diagnostics`
to the timer analyzer to validate windows and four corruption controls. Combined
means use disjoint active windows. This cohort measures short events, without
associating them with particular Erlang processes.

For kernel stages, the development runner's `--erts-wait-trace` requires
`--erts-boot-probe-only` and a packaged service. It builds the existing bounded
`scheduler_trace` profile and captures its symbol-sized ring through private
QMP/GDB endpoints after ready/abort observation, before retirement checks.
Normal kernels compile these hooks out. New records cover short finite private
CQ entry/return, counter rate, preparation, parking and timeout callback. The
trace-only observer payload uses its existing actual-layout charged allocation.
No new registration, timer or hot-path serial output is introduced.

`ports/erts/tests/check-wait-trace.py RUN/result.json --output CHECK.json`
requires complete thread/generation/deadline episodes and an unambiguous timer
selection. Dispatch correlation stays inside the same live syscall episode;
existing dispatch tags identify incoming TID without generation. Ring loss and
incomplete/repeated stages are reported and excluded. Capture and attribution
grant no readiness, cleanup or latency guarantee; debugger pause occurs after
the workload verdict and can perturb subsequent replacement qualification.

Add `--timer-irq` to require timer-branch and scan begin/end records. These
split target-to-acknowledged-branch time from branch-to-cutoff and
cutoff-to-selection time. The branch marker follows GIC acknowledgement and
read-only comparator/control/ELR sampling; it is not vector-entry or hardware
assertion timing. Exact same-LP intervals establish context. Non-IRQ scans,
changed comparators, incomplete context and unavailable records stay separate.

Add `--idle-wait` with `--timer-irq` to qualify pre-deadline idle intervals.
The analyzer finds the unique idle-loop symbol in the captured kernel and
verifies its executable `msr DAIFClr,#0xf; wfi` bytes. It requires the IRQ's
interrupted PC immediately after that block, an idle marker between park and
the target, matching enabled/unmasked comparator state, and no intervening
acknowledged IRQ. The idle marker precedes trace publication and the unmask/WFI
instructions; it does not acknowledge hardware sleep entry. These records
cannot distinguish host scheduling, emulator timer/injection behavior or the
unobserved vector/acknowledgement path. See the
[IRQ/idle checkpoint](../reports/investigations/2026-12-20-erts-timer-irq.md).

The focused runner's `--erts-qemu-timer-trace` additionally requires
`--erts-wait-trace`. It enables a fixed QEMU timer/GIC event set before service
admission and disables it after ready/abort observation, before stopped kernel
capture. It records QEMU/catalog identities, CPU/thread data and control failures.
The existing wait loop rejects an observed log size above 32 MiB; this monitored
threshold permits overshoot between checks and during external admission calls.
The complete guest process remains owned through termination on failure.

`ports/erts/tests/check-qemu-timer.py RUN/result.json --kernel-analysis KERNEL.json
--output CHECK.json` reproduces the supplied kernel analysis from its raw ring
and hash-matched executable. The installed log grammar has UTC microsecond
prefixes without thread IDs; shared QMP host-thread identities cannot assign
generic timer events to CPUs. Only complete ordered comparator-write groups
with one guest LP and still-future armed records establish that mapping.
Explicit GIC CPU/PPI raises and IAR reads supply the host interval.

Host/guest alignment is a conditional constant-offset model qualified by causal
programming/acknowledgement brackets and both timestamp quanta. Inconsistent
models yield no cross-clock phase estimates. Host logging perturbs execution,
and analyzer success retains a failed campaign outcome. See the
[host correlation plan](../plans/erlang-m5-qemu-timer.md) and
[results](../reports/investigations/2026-12-20-erts-qemu-timer.md).

The alternative `--erts-qemu-expiry-trace` profile requires the focused service
trace plus `--qemu-binary`, `--qemu-build-record` and `--qemu-event-catalog`.
It accepts an identified experimental diagnostic build using
`knytos.qemu-expiry.v1` and the qualified `g_poll-ms` backend, with executable
and catalog hashes checked before SDK work. It is mutually exclusive with the
installed timer/GIC profile. An uninstrumented source baseline can use the
binary/build-record options without host tracing. These options do not change
the normal emulator selection.

Build the source baseline before applying `ports/erts/qemu-probe/apply.py` to its
exact upstream identities. Keep configuration, compiler/SDK, dependencies,
baseline/diagnostic executable hashes and generated event catalog together.
See the [source-build plan](../plans/erlang-m5-qemu-expiry.md) and
[results](../reports/investigations/2026-12-20-erts-qemu-expiry.md).
The two-event probe retains at most 16 timing-only callback records in each
thread-local poll epoch and defers publication until the timer batch finishes.
It preserves the original timeout conversion and poll call. Overflow, missing
context and invalid phase/clock order remain unqualified.

`ports/erts/tests/check-qemu-expiry.py RUN/result.json --kernel-analysis KERNEL.json
--output CHECK.json` reproduces the kernel analysis and decomposes qualified
positive-timeout crossings using explicit QEMU virtual-clock fields. Exact
CPU/comparator identity joins qualified guest idle episodes; UTC prefixes do
not align the clocks. Keep readiness/error/zero/infinite returns separate.
The request-minus-remaining-time term is signed and can reflect another earlier
deadline or timeout-calculation age. Poll-span overrun does not isolate OS wait
behavior from host scheduling or probe overhead. Nanosecond units and a 16-ns
counter period do not establish clock sampling accuracy; observed poll samples
in the captured source profile lie on a 1-µs lattice. Analyzer success preserves
the campaign verdict, and source-build timings do not qualify the installed
bottle or a proposed timing-policy change.

The standalone Darwin `ports/erts/tests/run-host-poll.py --output NEW_DIRECTORY`
qualifies one-descriptor host waits without starting or changing QEMU. It builds
UBSan API controls before a bounded, fixed-size campaign comparing GLib,
direct select and direct poll with identical positive millisecond budgets.
`check-host-poll.py RUN/result.json --output CHECK.json` requires all samples
and controls, rejects readiness/errors in the timeout cohort and retains signed
clock-only effects. Outer thread CPU brackets inner wall samples; subtracting
it estimates time off CPU with accounting/sampling uncertainty, not a measured
kernel wake instant. The linked GLib's disassembly calls Darwin select, so the
QEMU “poll span” does not imply the native poll syscall. See the
[host plan](../plans/erlang-m5-host-poll.md) and
[qualification](../reports/investigations/2026-12-20-erts-host-poll.md).

The host runner's `--timer-policy` selects an isolated comparison of default and
`NOTE_CRITICAL` absolute Mach one-shot timers, plus GLib's original conversion.
`check-host-timer-policy.py RUN/result.json --output CHECK.json` requires all
4,800 observations with exact policy, deadline and epoch identities. The queue
owner retains timer state through EINTR and confirms deletion before reuse on
early readability/cancellation. Requested QoS is captured without changing it;
overrides and a kernel wake instant remain unobserved. Lower return lateness in
this [policy checkpoint](../reports/investigations/2026-12-20-erts-host-timer-policy.md)
does not qualify a QEMU integration or native deadline acceptance.

The [diagnostic plan](../plans/erlang-m5-timer-latency.md) and
[counter/stage plan](../plans/erlang-m5-counter-deadline.md) fix scope and limits.
The [stage measurements](../reports/investigations/2026-12-20-erts-wait-stages.md)
locate most observed backend excess before timer selection. The
[IRQ/idle plan](../plans/erlang-m5-timer-irq.md) narrows that interval to before
the acknowledged timer branch in bounded qualified idle samples; exact
host/emulator/exception-entry attribution remains open.
The earlier timer failure, default logger-handler removal and startup-rollback
incident remain open; diagnostic capture validation supplies no service-readiness
or orderly-shutdown qualification.

### Darwin main-loop wait

The [optional Darwin build](../../ports/erts/qemu-probe/README.md#darwin-main-loop-wait)
changes one call in QEMU 11.1.3's POSIX main loop. Its input is the minimum
timeout selected by QEMU and GLib. The upstream Darwin path rounds this value
up to milliseconds. The alternative uses a single absolute Mach deadline
for positive intervals through 10 ms with fewer than `FD_SETSIZE` interests.
Zero, infinite, longer and oversized-set calls use upstream `qemu_poll_ns`.
Other QEMU loops, Knytos counter deadlines, ERTS time units, sample refresh
and Erlang receive semantics keep their existing implementations.

The host captures Mach time before preparing the wait. It rounds the positive
interval upward to ticks once and arms an absolute `NOTE_CRITICAL` one-shot in
a private kqueue. It checks the registration receipt and adds the queue as
one readable descriptor to a copy of the complete GLib interest set. A single
blocking `g_poll` observes both sources. A queue wake requires one immediate
event consume, matching identity and deadline, one expiration and a clock at
or beyond the target. Concurrent readiness remains visible in the original
slots and return count. QEMU still decides which guest timers are due.

The call owns the queue and copy until it closes the sole queue descriptor,
including on early I/O, EINTR, registration errors and uncertain submission.
EINTR goes back to QEMU's ordinary dispatch path. The adapter never restarts
the timeout. An uncertain close stops the host process. This costs a transient
descriptor and a small allocation per eligible wait. The experiment requires
descriptor headroom within Darwin's select limit. Resource exhaustion and
power cost remain unqualified. The host request for minimal coalescing
provides no upper bound on delivery time.

For service runs without `--erts-wait-trace`, the alternative emulator options
require an identified non-diagnostic `g_poll-ms` or `darwin-mach-oneshot` build
and no event catalog. The runner records the actual executable hash even for
the installed emulator. The source expiry analyzer assumes millisecond rounding
and remains restricted to its original instrumented backend.
The [comparison plan](../plans/erlang-m5-darwin-poll.md) separates the archived
per-read service, histogram probe and current batched workload.

## Remaining work

The [timer record](../plans/erlang-m5-deferred-timer-latency.md) retains the
original failures and current profile limits. General latency and fairness,
failure reporting and coordinated shutdown retain separate acceptance gates.

This profile demonstrates authenticated arithmetic, process messaging, bounded
receive/timer execution, supervised OTP restart and bounded process-local
cleanup, embedded application lifecycle APIs and image-backed code-server
loading, headless standard-I/O log routing and read-only release-image file
services, minimal kernel application boot and an image-loaded supervised
application under kernel/stdlib. It does not qualify full
`erl_start`/release boot, general
module replacement/purge beyond the bounded in-image workload or live-process cleanup, managed GC failure paths,
native stack bound reporting, driver/NIF/socket dispatch, writable storage,
general I/O recovery, periodic time-correction accuracy or ordered shutdown. Unsupported
memory-accounting and debugger/Unix-port paths
remain explicit terminal rejections. No Unix signal backend is introduced.

The fixed service entry now runs real `erl_init` and three static builtin NIFs.
The bounded builtin workload uses 32 workers in groups of four: private buffer
write/read/iovec/wipe and invalid-input checks, 32 zlib compression round trips,
normal per-worker GC, exact exit monitors and native process-local cleanup.
One original five-second workload deadline bounds all groups. These observations
qualify neither generic NIF APIs nor shared-buffer concurrency, allocation
failure, module unload, interrupted native calls or orderly VM teardown.

The default component-qualification export does not apply the experimental
patch. General lifecycle/cleanup qualification remains a separate M5 gate.
The next execution work is full release boot, broader library coverage and coordinated
native VM shutdown, alongside general process
retirement and the interface/lifecycle gates.
Broader multiple-scheduler workloads and sustained timer pressure remain open.
