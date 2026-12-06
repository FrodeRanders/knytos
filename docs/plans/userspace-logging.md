# Structured userspace logging and independent sinks

Proposal, 2026-11-29. This is an architectural review and staged plan; no new
logging capture, subscription, storage or export path is implemented by it.
The first producer-side increment below is implemented alongside the ERTS work.

## Current implementation

[`knytos_rt::logln!`](../../crates/knytos-rt/src/log.rs) formats into a fixed
256-byte buffer. The kernel's `sys_log_str` copies at most 256 bytes and writes
text with LP/ASID and monotonic console timestamp directly to serial. The
[C console adapter](../../crates/knytos-cabi/src/native.rs) also funnels complete
lines and full buffers through that syscall. Neither path produces a structured
retained log stream. The [kernel logger](../../crates/catten/src/log/mod.rs)
explicitly has no in-memory log buffer or persistent log storage.

[`observe`](../reference/observability.md) supplies statistics snapshots and a
bounded sample history, with optional object-store archiving. The existing
[`otlp` service](../reference/otlp-export.md) exports **metrics**, using
`ExportMetricsServiceRequest`. It does not export userspace logs. Its current
HTTP/IPv4 transport is explicitly unauthenticated cleartext, with no disk spool.
Reusing its bounded operation ownership is useful; enabling its existing
configuration does not enable log export or authenticated network transport.

## Implemented producer increment

The Rust runtime now offers allocation-free `log_event!` with a severity and
compile-time-validated literal log ID. IDs contain 1–48 ASCII letters, digits,
dots, underscores or hyphens and start with a letter/digit. Dynamic callers can
use the checked `LogId::new` constructor and `log::event` directly. These fields
are application metadata, not source identity or filesystem authority.

```rust
knytos_rt::log_event!(knytos_rt::log::Level::Info, "observe.history", "history ready");
```

It emits `[log level=INFO id=observe.history] history ready` through the existing
console syscall. The kernel still supplies LP/ASID and its monotonic prefix.
The operational `observe` startup announcement uses this API; its existing
message body is retained. Existing `logln!` callers keep their ordinary text.

Both Rust front ends now truncate only at UTF-8 boundaries and append
` [truncated]` when bytes are lost, within the same 256-byte payload limit.
Previously a split multibyte character could make the kernel replace the whole
message with its non-UTF8 diagnostic. Once truncated, subsequent formatting
fragments cannot overwrite the marker. Exactly fitting records are unmarked.
This change does not alter the C console's byte buffering or ERTS's independent
bounded terminal formatter.

All **73 runtime unit tests** pass, including five logging tests covering exact
capacity, multibyte characters at every remaining capacity, marker placement,
namespace rejection and structured fields. Workspace formatting passes. Host
Cargo tests run from outside the repository with its absolute manifest path,
following the existing host-tool convention, so the freestanding `build-std`
configuration is not applied. The initial in-repository attempt failed with
`E0152: duplicate lang item in crate core: sized`; it is not counted as passing.

The generation-qualified capture/read API, routing, live subscriptions, local
storage and OTLP Logs export remain the following implementation stages.

The C ABI now offers `knytos_log_event` in all profiles, with separate
`KNYTOS_LOG_EVENT_*` severity constants. The existing AtomVM constants retain
their values. It borrows an explicit-length ID and UTF-8 body synchronously,
rejects control/line-separator characters and bodies over 4096 bytes, and keeps
the caller's truncation flag unchanged on rejection. Success returns a 0/1
truncation flag after emitting through the existing 256-byte console boundary;
that flag is no delivery or durability receipt. Ordinary C and native ERTS
registry probes exercise the front end without allocating or calling a service.
ERTS's independent terminal diagnostic path is unchanged. All 14 C ABI host
unit tests pass, including borrowed input/severity validation. The
[registry qualification](../reports/milestones/2026-11-29-erts-safe-hash.md)
observes ordinary C records, two worker DEBUG records and marked UTF-8
truncation in the full 133-case guest campaign.

The experimental official BEAM headless I/O backend maps stdout compatibility
to INFO `erts.stdout` and stderr to ERROR `erts.stderr`. There is no interactive
stdin/terminal producer: input and terminal requests reject. Actual OTP I/O
formatting feeds validated, escaped UTF-8 records through `knytos_log_event`,
with 4096-byte request admission and 128-byte body framing to avoid truncation.
The route comes from the logical Erlang stream, independent of the C runtime's
shared stdout/stderr object. Acceptance means synchronous log copying, not sink
delivery or durability; an error after partial output does not authorize replay.
The [qualification](../reports/milestones/2026-12-05-erts-log-io.md) covers two
supervised output services and four completed producers in one VM. Kernel source
identity remains LP/ASID; no per-Erlang-PID subscription, file persistence or
network log sink is added.

The native OTP `knytos_erts_logger` handler now sends events directly with native
severity and a configurable diagnostic ID, default `erts.otp`. Emergency/alert/
critical map to FATAL, error to ERROR, warning to WARN, notice/info to INFO and
debug to DEBUG; the body retains the original OTP level. Each handler accepts
`config => #{log_id => <<"myapp.orders">>}` with the same bounded ID grammar.
Public OTP domain/level filters and handler updates separate logical streams.
An explicit aggregate uses `filters => []` and `filter_default => log`, because
OTP's default handler filters custom domains. Every stream still reaches the
common console with kernel-supplied identity. This is producer-side routing,
not retained capture, independent files or network publication. See
[the native routing contract](../reference/erts-boot-probe.md#native-otp-event-routing)
and [qualification](../reports/milestones/2026-12-06-erts-native-logger.md).

C runtime termination now adds `c.runtime` fields: INFO for exit statistics and
ERROR for abort/unclosed-pollset diagnostics. The existing message bodies and
kernel source prefix remain available to console observers. This extends
producer metadata; capture, filtered subscriptions and independent sinks remain
the next logging subsystem work. The
[pollset qualification](../reports/milestones/2026-11-29-erts-pollset.md)
passes 135 guest cases and three controls, observing 42 structured runtime
exits, 92 structured aborts and an unclosed-owner error. All 18 C ABI and
77 runtime host unit tests pass.

The C/ERTS campaign's console reader now waits for complete newline-terminated
records before checking source identity or exit evidence. Four host tests
cover chunked exit statistics, an unsafe prefix-only control, a split ASID and
adjacent sources. A stream read can end inside a record; the future native
record protocol likewise needs explicit framing before publication.

The [common check-I/O qualification](../reports/milestones/2026-11-29-erts-check-io.md)
adds an INFO `erts.io` success record after actual common initialization,
one-shot timer interest, exact worker joins and terminal backend stop. It uses
the same checked C front end and console framing. Terminal constructor and
unsupported-dispatch diagnostics retain their existing bounded emergency path;
this increment adds no routing or sink dependency to startup.

The [progress startup qualification](../reports/milestones/2026-11-29-erts-progress-init.md)
adds INFO `erts.startup.progress` after actual roster/queue construction,
balanced unmanaged references and exact worker joins. Constructor failures and
unsupported registration retain the bounded emergency path. The new namespace
uses the existing checked C producer; capture, separate storage and export
remain independent implementation stages.

The [late-startup qualification](../reports/milestones/2026-11-29-erts-late-startup.md)
adds INFO `erts.startup.late` after actual CPU fallback, allocator callback,
thread-event, errno and microstate synchronization setup. It uses the same
checked C front end, while terminal preparation failures retain their bounded
emergency report. Separate capture, log-ID/domain routing and independent sinks
remain the following logging stages.

The [worker capacity prerequisite](erlang-m5-worker-capacity.md) adds checked
INFO `erts.startup.workers` after the complete native worker cohort joins and
its event borrows end. This remains console producer metadata; capture,
per-source files and network export are still unimplemented.

The [environment startup step](erlang-m5-sys-env.md) adds INFO
`erts.startup.environment` after real common tree operations, worker joins and
local/global clear. Its CRT rejects invalid startup configuration before C
constructors with ERROR `c.runtime`. These remain producer records through the
console, with independent capture and sinks still open.

The [platform startup step](erlang-m5-sys-init.md) emits INFO
`erts.startup.platform` after native stream/float initialization, numeric
conversion checks and exact worker joins. Capture, per-source files and network
export remain unimplemented.

The [integrated early-startup step](erlang-m5-early-init.md) emits INFO
`erts.startup.early` after the real timer observation and exact worker join.
It uses the same checked producer metadata and common console; independent
capture and sinks remain open.

The [common time-core step](erlang-m5-time-core.md) emits INFO
`erts.startup.time` after finite poll checks and exact worker join. Independent
capture, per-source files and network export remain open.

The [VM foundation step](erlang-m5-vm-foundation.md) emits INFO
`erts.startup.foundation` after literal/identifier checks and exact worker joins.
Independent capture and sinks remain open.

The [process-index startup step](erlang-m5-process-core.md) emits INFO
`erts.startup.process` after actual empty-table checks, process TSE callback and
exact worker join. Independent capture and sinks remain open.

The [scheduler-layout step](erlang-m5-scheduler-layout.md) emits INFO
`erts.startup.schedulers` after actual layout inspection and exact worker join.
Independent capture and sinks remain open.

The [post-scheduler step](erlang-m5-post-scheduler.md) emits INFO
`erts.startup.post` after actual topology/GC inspection, heap-boundary checks
and exact worker join. Independent capture and sinks remain open.

The [code-table foundation](erlang-m5-code-foundation.md) emits INFO
`erts.startup.code` after actual empty-table/sentinel checks and exact worker join.
Independent capture and sinks remain open.

The [atom step](erlang-m5-atom-core.md) emits INFO `erts.startup.atoms` after
actual table/literal/binary checks, worker lookups and exact join. Independent
capture and sinks remain open.

The [empty VM table step](erlang-m5-table-core.md) emits INFO `erts.startup.tables`
after actual empty-table/pool checks, worker lookups and exact join. Independent
capture and sinks remain open.

The [BIF metadata step](erlang-m5-bif-core.md) emits INFO `erts.startup.bifs`
after actual trap/literal/key/OS checks, disabled-loader paths and exact worker
join. Independent capture and sinks remain open.

The [term core qualification](../reports/milestones/2026-12-02-erts-term-core.md)
adds INFO `erts.terms` after actual hash/map checks and exact worker join, and
`erts.terms.control` for the original-provider IOV counterexample. Both use the
checked C front end and common console framing. The terminal injection path
keeps its bounded emergency formatter. Independent capture, subscriptions and
file/network sinks remain open.

The [empty code-storage step](erlang-m5-code-storage.md) emits INFO
`erts.code.storage` after actual constructor and empty-lookup checks plus exact
worker join. Terminal rejection keeps the existing bounded emergency path.
Independent capture/subscriptions and file/network sinks remain open.

The [value-copy step](erlang-m5-value-copy.md) emits INFO `erts.values` after
actual sizing/copying, map/fun checks, exact worker join and explicit normal
binary-reference release. Rejection retains the bounded emergency formatter.
Independent capture/subscriptions and file/network sinks remain open.

The [binary I/O queue step](erlang-m5-io-queue.md) emits INFO `erts.ioq` after
actual ownership/rollback/drain checks and exact worker handoff. Two
`erts.ioq.control` records retain the original-provider counterexamples.
Independent capture/subscriptions and file/network sinks remain open.

The [trace metadata step](erlang-m5-trace-metadata.md) emits INFO
`erts.trace.metadata` after actual metadata reads and exact worker join. The
ERTS logger atom is metadata only; system-message dispatch remains unsupported.
Independent capture/subscriptions and file/network sinks remain open.

The [pseudo-process value step](erlang-m5-process-values.md) emits INFO
`erts.process.values` after actual dictionary/BIF work, exact worker join and
plain-fragment cleanup. Independent capture/subscriptions and file/network
sinks remain open.

The [tuple/list BIF step](erlang-m5-tuple-bifs.md) emits INFO `erts.bif.tuples`
with actual ERTS logical baseline/fragment byte values after exact worker join
and cleanup. These diagnostics are separate from kernel backing charges.
Independent capture/subscriptions and file/network sinks remain open.

The [iolist step](erlang-m5-iolist.md) emits INFO `erts.iolist` after exact
worker join and known normal-reference release. INFO `erts.iolist.control`
records the original zero-capacity counterexample. Independent capture,
subscriptions and file/network sinks remain open.

The [literal-scan step](erlang-m5-literal-scan.md) emits INFO
`erts.literal.scan` after exact join and known plain-fragment cleanup.
It retains severity/log-ID console framing; independent capture and file/network
sinks remain open.

The [code-lifecycle step](erlang-m5-code-lifecycle.md) emits INFO
`erts.code.lifecycle` after exact worker join. It preserves common-console
severity/log-ID framing; independent capture and file/network sinks remain open.

The [native-function step](erlang-m5-nfunc.md) emits INFO `erts.nfunc` after
exact join and plain wrapper/empty-PSD cleanup. INFO `erts.nfunc.control` records
the original constructor's uninitialized owner bytes before explicit repair.
Both use common-console framing; independent capture and file/network sinks remain open.

The [guard-dispatch step](erlang-m5-guard-dispatch.md) emits INFO
`erts.guard.dispatch` after exact join, actual plain-fragment cleanup and known
input-binary release. It preserves common-console framing; independent capture
and file/network sinks remain open.

The [environment-BIF step](erlang-m5-env-bifs.md) emits INFO `erts.env.bifs`
after exact join, global tree clear and actual plain-fragment cleanup. It preserves
common-console severity/log-ID framing; independent capture and file/network
sinks remain open.

The [math-BIF step](erlang-m5-math-bifs.md) emits INFO `erts.math.bifs` after
exact join and plain-fragment cleanup. INFO `erts.math.control` records the
original errno control after its own successful cleanup. Both preserve common-
console severity/log-ID framing; independent capture and file/network sinks
remain open.

## Proposed model

Capture a record once, preserve its source identity, and fan it out to
independent sinks. The common console becomes one aggregate view. Per-domain
and per-log-ID separation should be available without requiring every producer
to create files or establish a network connection.

```mermaid
flowchart LR
    R["Rust / C / Erlang producers"] --> C["Bounded native capture"]
    K["Kernel records"] --> C
    C --> L["Native userspace log router"]
    L --> V["Console aggregate / filtered live views"]
    L --> S["Bounded rotating local storage"]
    L --> O["OTLP log export"]
    O --> E["External Collector / Vector / log backend"]
```

Prefer a small bounded kernel capture/tap at the existing emission boundary,
with routing and all storage/network work in userspace. This covers existing
producers and early messages without requiring service discovery or IPC from
inside the logging syscall. Exact admission, source notification and read API
remain design work; the diagram does not claim those mechanisms exist today.
Keep the existing direct early/fatal console path until capture and service
handover are qualified. Emergency logging must work without allocation, name
lookup, a collector, storage, networking or reentry into a held logger lock.

An ordinary structured SDK entry can add severity, logger/log ID and bounded
attributes. Plain text records can leave severity unspecified and use a default
log ID; do not infer authoritative metadata from message prefixes. A caller's
embedded Erlang PID is application metadata, separate from its OS domain.

## Record identity and ordering

| Field | Meaning and authority |
| --- | --- |
| Node and boot/session identity | Distinguish nodes and rebooted counter/ASID namespaces |
| ASID **and domain generation** | Capture together from the exact emitting root; never reconstruct from a later ASID lookup |
| Principal and deployed artifact identity, where available | Capture from trusted launch/runtime state; service labels do not establish authority |
| Thread identity/generation and LP, where available | Diagnostic origin, not a capability or permission to inspect another domain |
| Log ID / logger namespace | Bounded application-selected category such as `erts.scheduler` or `orders.audit`, scoped to its authenticated producer |
| Monotonic timestamp and source sequence | Stable local ordering and loss detection; sequences include an explicit session/reset identity |
| Optional UTC timestamp and validity | Use an actual synchronized mapping; never present boot-relative ticks as Unix time |
| Severity, body and bounded typed attributes | Preserve structured data and explicit truncation; application fields cannot overwrite trusted identity |

Define per-source order and router ingest order separately. A merged console
does not establish causal or globally chronological order across LPs/nodes.
Represent overwritten/dropped ranges explicitly. A “total flow” means the
aggregate selected stream with observable loss, not an unqualified lossless
delivery guarantee.

Map exported records to the [OpenTelemetry Logs Data Model](https://opentelemetry.io/docs/specs/otel/logs/data-model/):
resource describes origin, instrumentation scope describes the logger, and log
records carry severity/body/attributes and optional trace context. Keep native
generation/session/sequence fields as explicit attributes rather than claiming
an unreviewed semantic-convention mapping.

## Frameworks and placement

| Candidate | Useful role in Knytos |
| --- | --- |
| [OpenTelemetry Logs](https://opentelemetry.io/docs/specs/otel/logs/) and [Collector](https://opentelemetry.io/docs/collector/configuration/) | Interoperable record/export model and external receiver/processor/exporter pipelines. Recommended network boundary; add actual OTLP Logs encoding and acknowledgement handling |
| [Vector](https://vector.dev/docs/reference/configuration/sinks/file/) | External collector/routing option, particularly templated per-event file paths and multiple sinks. Its file sink does not itself promise synchronized durable writes; distinguish output acceptance from durable storage |
| Rust [`tracing`](https://docs.rs/tracing/latest/tracing/) | Producer-side structured events/spans and subscriber integration. Evaluate a bounded native subscriber and actual target feature selection before adopting a dependency; it does not supply the OS capture, custody or storage contract |

Use these interfaces and proven pipeline concepts with Knytos's native owned
operations. Running a complete Collector or Vector inside Knytos would require
separate runtime/platform porting and is not a prerequisite for native logging.
External deployment can provide richer routing and backend integrations first.

## Sink behavior

- **Console and live views:** retain a common aggregate and support filtering
  by captured domain generation, log ID and severity. Restrict global reads to
  an appropriate observer capability; ordinary applications see only authorized
  sources. A sink must not reingest its own console output and create a loop.
- **Local storage:** partition by captured identity, for example node/boot/
  domain-generation/log-ID, with bounded retention and rotation. Treat paths as
  display/namespace mappings, not caller-supplied filesystem authority. Bound
  stream cardinality, open writers and total bytes. Use the actual native
  filesystem/object-store service contract; rotated object-store chunks are an
  initial alternative to assuming POSIX appendable files. Define a persistent
  format and interrupted-write/recovery behavior before claiming durability.
- **Network:** emit OTLP Logs to an explicitly configured authorized destination.
  Keep batching, retry, partial acceptance and optional spooling independent of
  console/local views. Review authenticated transport before logs containing
  sensitive application data leave the node. Existing metric-export transport
  qualification is not a log-export qualification.

Every sink needs a bounded queue, original sponsorship, explicit loss counters
and a selected slow-consumer policy. Normal diagnostic emission must not wait
for disk or a remote collector. An audit-grade durable API, if required, is a
separate explicit operation with its own admission/completion contract; merely
selecting a log ID named `audit` does not create durable acknowledgement.

Capture must perform no file/network I/O or callback beneath kernel producer
guards. Notify only after those guards leave. Subscribers register against the
actual source, recheck availability and retain one deadline across unrelated
wakes. A notification is a hint; observe records through their owners. Sink
operations retain pending calls, buffers and exact source identity until
confirmed completion/cancellation; timeout grants no replay or early release.
Use existing owned memory, connection, endpoint and socket APIs throughout.

## Staged implementation and qualification

1. Define the bounded record and capture/read/notification contract, admission,
   identity capture, loss policy and capability-scoped reads. Qualify boot,
   source exit, ASID/generation reuse, concurrent LPs, malformed input,
   truncation, queue saturation and subscriber cancellation. Any syscall/launch
   ABI change must update and rebuild the complete ABI cohort.
2. Add the native router with console aggregation and filtered live views.
   Preserve early/fatal logging and existing boot/test witnesses. Verify no
   duplicate console records or routing recursion, and progress with absent,
   restarting and stalled consumers. Assess logging cost under sustained load.
3. Add bounded local rotation and OTLP Logs export as independent sinks. Test
   unavailable/slow storage and collector, partial network acceptance, storage
   exhaustion, rotation, restart and interrupted persistence. Show that one
   stalled sink cannot block another or retain unbounded memory/authority.
4. Connect the structured Rust front end to native records, add a C front end
   and an Erlang Logger handler once its runtime is available. Preserve OS
   identity while attaching application
   logger/PID/trace metadata. Keep ERTS's bounded terminal diagnostics on the
   emergency path without allocating or calling the logging service.

The Erlang runtime port remains the active implementation work. This proposal
can be implemented as a separate subsystem step without coupling allocator
startup or terminal ownership to a new service dependency.
