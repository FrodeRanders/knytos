# Historical reports

Everything below is a **point-in-time record**. Reports retain original
symptoms, findings, commit references, and validation evidence even after the
code changes. For current behavior, consult source/tests, the manual's status
appendix, and the living [`architecture/`](../architecture/README.md) and
[`reference/`](../reference/README.md) documents.

## Audits

The [audit archive](audits/README.md) indexes dated execution records. The
[December security review](audits/2026-12-26-security-review.md) includes
the original gate failure and a digest-based recovery procedure for pre-rename
records. The [P-384 follow-up](audits/2026-12-27-security-dependencies.md)
records the changed graph and fresh qualification. The following references
track ongoing work.

| Need | Document |
| --- | --- |
| Engineering lessons and failure patterns | [Security engineering](../guides/security-engineering.md) |
| Current dispositions, remaining gates and unresolved incidents | [Security status](../reference/security-remediation.md) |
| Ownership, cleanup and recovery boundaries | [Cleanup contracts](../reference/cleanup-recovery.md) |
| Detailed contributor requirements | [Subsystem contracts](../reference/contributor-contracts.md) |

## Investigations

- [ERTS timer deadlines with a Darwin QEMU main-loop wait](investigations/2026-12-26-erts-darwin-poll.md)
- [ERTS Darwin one-shot timer policy](investigations/2026-12-20-erts-host-timer-policy.md)
- [ERTS hosted wait-boundary measurements](investigations/2026-12-20-erts-host-poll.md)
- [ERTS QEMU poll and virtual-timer expiry](investigations/2026-12-20-erts-qemu-expiry.md)
- [ERTS host timer/GIC correlation](investigations/2026-12-20-erts-qemu-timer.md)
- [ERTS timer IRQ and idle-interval attribution](investigations/2026-12-20-erts-timer-irq.md)
- [ERTS counter-deadline correction and wait-stage measurements](investigations/2026-12-20-erts-wait-stages.md)
- [ERTS receive-wait and refresh-query measurements](investigations/2026-12-19-erts-timer-latency.md)
- [ERTS M5 continuation and intermittent timer deadline](investigations/2026-12-19-erts-continuation.md)
- [Object-store extent selection](investigations/2026-11-28-object-store-extent-selection.md)
- [AArch64 CI minimal boot timeout](investigations/2026-11-24-aarch64-minimal-timeout.md)
- [AArch64 CI firmware boot selection](investigations/2026-11-22-aarch64-uefi-boot.md)
- [Fusion ARM self-test fixture panics](investigations/2026-11-15-fusion-arm-selftest-panic.md)
- [Fusion ARM early-console and platform bring-up](investigations/2026-11-15-fusion-arm-console.md)
- [X86 kernel SysV/SSE2 qualification](investigations/2026-11-15-kernel-sse2.md)
- [X86 SysV/SSE2 runtime ABI 4 qualification](investigations/2026-11-15-x86-sysv-abi.md)
- [Freestanding x86 soft-float future-incompatibility warning](investigations/2026-11-15-x86-softfloat-future-incompatibility.md)
- [Upstream review before possible fork detachment](investigations/2026-11-05-upstream-review.md)
- [Native OTLP export and CPU pressure accounting](investigations/2026-10-31-native-otlp.md)
- [Minimal boot idle activity](investigations/2026-10-31-minimal-idle-profile.md)
- [Kafka soak scratch-window exhaustion](investigations/2026-09-14-kafka-soak-scratch-window-exhaustion.md)
- [DMA isolation and hostile-device security](investigations/2026-08-30-dma-security.md)
- [Frame-allocator interrupt-masking latency](investigations/2026-08-16-frame-allocator-irq-latency.md)
- [Live-upgrade stall](investigations/live-upgrade-stall.md)
- [Scheduler investigation](investigations/scheduler.md)
- [Intermittent AArch64 SMP context-switch panic](investigations/smp-context-switch-panic.md)

## Milestone records

- [Client cancellation during node shutdown](milestones/2026-12-26-erts-client-node.md) — a retained server reply token, local client cancellation, exact joins and separate cooperative retirement receipts.
- [Active RPC during node shutdown](milestones/2026-12-23-erts-rpc-node.md) — a held call, separate client and server receipts, and the initial failed run.
- [Late reply after OTP retirement](milestones/2026-12-23-erts-late-reply.md) — a signed successor verifies rejection of the held reply and a fresh call to the original server.
- [Accepted RPC during OTP replacement](milestones/2026-12-23-erts-rpc-stop.md) — a held reply, moved payload and exact service worker join before acknowledged retirement.
- [OTP replacement deadline retention](milestones/2026-12-23-erts-retain-deadline.md) — the lifecycle request and runtime both preserve the earlier deadline in either ordering.
- [Node shutdown during OTP replacement](milestones/2026-12-23-erts-overlap-stop.md) — a shorter deadline with one stop dispatch and no successor launch.
- [OTP deadline inheritance](milestones/2026-12-23-erts-node-deadline.md) — idle and busy deployments inherit the shorter node phase deadline at dispatch.
- [Blocked OTP application during node shutdown](milestones/2026-12-23-erts-node-stalled.md) — forced application retirement, cooperative agent shutdown and guest power-off.
- [Signed node shutdown with OTP](milestones/2026-12-23-erts-node-stop.md) — idle and busy services join their workers before acknowledged node retirement and guest power-off.
- [Forced retirement during OTP shutdown](milestones/2026-12-23-erts-stalled-stop.md) — a blocked preparation callback and successful replacement without cleanup acknowledgement.
- [Replacement during OTP startup](milestones/2026-12-22-erts-partial-stop.md) — a held application start, unacknowledged domain abort and exact retirement before successor launch.
- [Busy ERTS shutdown](milestones/2026-12-22-erts-busy-stop.md) — supervised batch drain on both schedulers and cancellation of a retained native timer.
- [Native ERTS worker joins](milestones/2026-12-22-erts-native-join.md) — acknowledged retirement of the idle two-scheduler fixture after six exact joins.
- [Native OTP application stop](milestones/2026-12-22-erts-otp-stop.md) — signed retirement dispatch, supervised callbacks and the remaining native shutdown boundary.
- [Checked C lifecycle request view](milestones/2026-12-21-erts-lifecycle-request.md) — authenticated reason/deadline copies and acknowledged native C retirement; orderly ERTS shutdown remains open.
- [Native service UTC refresh and init completion](milestones/2026-12-06-erts-clock-refresh.md) — periodic authorized samples under the original age limit; exact boot-worker completion separates readiness from script progress.
- [Native OTP code generations and soft purge](milestones/2026-12-06-erts-code-generations.md) — two simultaneous versions, explicit migration, refused/successful soft purge and retained literal values.
- [Native BEAM init as first system process](milestones/2026-12-06-erts-init-root.md) — registered init is the upstream first process; separate bounded startup observer and native/managed PID correlation.
- [Native BEAM erl_init and static builtins](milestones/2026-12-06-erts-erl-init.md)
- [Native BEAM standard OTP release scripts](milestones/2026-12-06-erts-systools-boot.md)
- [Native BEAM system processes and nonempty on-load callbacks](milestones/2026-12-06-erts-system-processes.md)
- [Official BEAM image-backed boot-file startup](milestones/2026-12-06-erts-image-boot.md)
- [Native BEAM shared ETS and table ownership](milestones/2026-12-06-erts-shared-ets.md)
- [Native BEAM library-only dependencies](milestones/2026-12-06-erts-library-dependencies.md)
- [Official BEAM on two normal schedulers](milestones/2026-12-06-erts-two-schedulers.md)
- [Native OTP logger severity and diagnostic streams](milestones/2026-12-06-erts-native-logger.md)
- [Native BEAM application dependency bundles](milestones/2026-12-06-erts-service-dependencies.md)
- [Native BEAM application packaging and persistent service](milestones/2026-12-05-erts-service-package.md)
- [Official BEAM image-loaded application under kernel and stdlib](milestones/2026-12-05-erts-release-application.md)
- [Official BEAM minimal kernel boot](milestones/2026-12-05-erts-kernel-boot.md) — actual kernel supervision with integrated code, file and logging services; extended heap and aligned ownership qualification.

- [Official BEAM read-only release files](milestones/2026-12-05-erts-file-image.md) — actual file services, cursor ownership and provider-loss checks over signed image bytes.

- [Official BEAM headless standard I/O](milestones/2026-12-05-erts-log-io.md) — stdout/stderr compatibility routes to named native log streams, with no stdin or terminal.

- [Official BEAM code server and immutable module image](milestones/2026-12-05-erts-code-server.md) — real code-server startup, public module-loading APIs and bounded managed execution from signed image bytes.

- [Official BEAM native logger service](milestones/2026-12-04-erts-logger-service.md) — public OTP handler configuration, independent log-ID sinks, a combined console stream and normal service/ETS teardown.

- [Official BEAM actual init and embedded boot script](milestones/2026-12-04-erts-init-script.md) — real init parser/boot loop, script interpreter, kernel-process controller handshake and startup notification.

- [Official BEAM embedded OTP application lifecycle](milestones/2026-12-04-erts-application.md) — real controller/master, load/start/stop/unload APIs, contextual configuration and ordered lifecycle callbacks.

- [Official BEAM process exit and supervised restart](milestones/2026-12-04-erts-process-restart.md) — monitored exits, permanent-child replacement, timer cleanup, supervisor-tree stop and dedicated OTP report routing.

- [Official BEAM supervised OTP service](milestones/2026-12-04-erts-otp-service.md) — real supervisor/gen_server, 1,000 calls, casts, system messages and a timer reply in a signed small-memory capsule.

- [Official BEAM process messages and timers](milestones/2026-12-04-erts-message-timers.md) — 1,000 round trips, selective receive, timer cancellation and a fixed deadline amid unrelated messages.
- [First official BEAM execution](milestones/2026-12-04-erts-first-beam.md) — signed native interpreter, real scheduler cohort, authenticated preloads and recursive Erlang computation.
- [Native math BIFs](milestones/2026-12-04-erts-math-bifs.md) — 24 real entry points, finite-result errno policy, original-provider control and worker FP isolation.
- [Environment term BIFs](milestones/2026-12-04-erts-env-bifs.md) — actual Unicode/byte conversions, independent results, locked failure prefixes and native OS policy.
- [Generated guard dispatch and binary slicing](milestones/2026-12-03-erts-guard-dispatch.md) — actual generated bindings, catalog provenance, bitwise slice oracles and retained late dispatch failures.
- [Inactive native-function wrappers](milestones/2026-12-03-erts-nfunc.md) — real allocation/reuse/destruction, shared NIF-owner initialization, original-body control and native empty-PSD cleanup.
- [Code-lifecycle metadata](milestones/2026-12-03-erts-code-lifecycle.md) — actual release/purge constructors, two bounded metadata exports, worker request-limit atomics and complete prefix retention.
- [Bounded literal-reference scans](milestones/2026-12-03-erts-literal-scan.md) — real unpublished Process, absent-range and register-budget corrections, bounded scans and managed-operation rejection.
- [Nonyielding iolist helpers](milestones/2026-12-03-erts-iolist.md) — shared zero-capacity correction, exact byte/size oracles and owned traversal stacks through worker join; yielding BIFs/iovecs remain open.
- [Native tuple/list BIFs and logical memory](milestones/2026-12-03-erts-tuple-bifs.md) — exact value/copy oracles, fragment ownership and memory diagnostics; opcode/trap activation and managed execution remain open.
- [Unpublished pseudo-process values](milestones/2026-12-03-erts-process-values.md) — actual empty-process construction, dictionary BIFs/copy, heap fragments and exact worker cleanup; live scheduling/GC remains open.
- [Native trace metadata](milestones/2026-12-03-erts-trace-metadata.md) — actual legacy-session/hash/breakpoint metadata, exact worker reads and terminal constructor retention; dispatcher/trap activation remains open.
- [Transactional native binary queues](milestones/2026-12-03-erts-io-queue.md) — complete preparation, shared append/prepend corrections, reference ownership, rollback and worker handoff.

- [Native value copying and interpreter lookups](milestones/2026-12-03-erts-value-copy.md) — actual flat sizing/copying, map/fun helpers and binary-reference ownership through exact worker join.

- [Native empty catch and code-range storage](milestones/2026-12-02-erts-code-storage.md) — actual loader storage constructors, immutable empty lookups and retained allocation prefixes.

- [Native term hashes and static maps](milestones/2026-12-02-erts-term-core.md) — actual portable/internal hashes, static flatmap/HAMT construction and a shared IOV tail correction.

- [Native BIF metadata](milestones/2026-12-02-erts-bif-core.md) — actual trap exports/shared fun literals, process-info keys, native OS identity and disabled dynamic-loader paths.
- [Native empty VM tables](milestones/2026-12-02-erts-table-core.md) — actual export/record/module/registration constructors and message-reference pool; active mutation and execution remain open.
- [Native atom initialization](milestones/2026-12-02-erts-atom-core.md) — actual predefined atoms, startup insertion, worker lookup and fixed binary factories.
- [Native code-table foundation](milestones/2026-12-02-erts-code-foundation.md) — actual debugger/code indices and empty fun tables; interpreter execution remains open.
- [Native post-scheduler initialization](milestones/2026-12-02-erts-post-scheduler.md) — actual topology/GC startup and heap normalization; scheduler/managed execution remains open.
- [Complete native ERTS scheduler-layout construction](milestones/2026-12-02-erts-scheduler-layout.md)
- [Native ERTS filename policy and process-index startup](milestones/2026-12-01-erts-process-core.md)
- [Native ERTS pre-scheduler VM foundation](milestones/2026-12-01-erts-vm-foundation.md)
- [Common ERTS time initialization and finite native deadlines](milestones/2026-11-30-erts-time-core.md)
- [Integrated native ERTS early startup](milestones/2026-11-30-erts-early-init.md)
- [Native ERTS platform completion and IEEE controls](milestones/2026-11-30-erts-sys-init.md)
- [Launch configuration, envp and native ERTS environment](milestones/2026-11-30-erts-sys-env.md)
- [Native ERTS worker capacity](milestones/2026-11-29-erts-worker-capacity.md)
- [Common ERTS CPU fallback and late thread startup](milestones/2026-11-29-erts-late-startup.md)
- [Common ERTS thread-progress and queue startup](milestones/2026-11-29-erts-progress-init.md)
- [Common ERTS check-I/O initialization and native poll API](milestones/2026-11-29-erts-check-io.md)
- [Native ERTS poll wake and local stop](milestones/2026-11-29-erts-poll-wake.md)
- [Common ERTS adaptive-fit constructor startup](milestones/2026-11-29-erts-afit-start.md)
- [Common ERTS Unicode prerequisite](milestones/2026-11-29-erts-unicode.md)
- [Common ERTS early runtime state and deployment capacity](milestones/2026-11-28-erts-early-state.md)
- [Terminal ERTS allocator failures](milestones/2026-11-28-erts-allocator-fatal.md)
- [Common ERTS utilities and caller-owned terms](milestones/2026-11-28-erts-common-utils.md)
- [Common ERTS allocator utility bootstrap](milestones/2026-11-28-erts-allocator-bootstrap.md)
- [Native ERTS system allocator](milestones/2026-11-28-erts-system-allocator.md)
- [Native ERTS common millisecond sleep](milestones/2026-11-28-erts-native-sleep.md)
- [AtomVM native request cancellation](milestones/2026-11-25-atomvm-native-cancellation.md)
- [AtomVM scoped native service calls](milestones/2026-11-25-atomvm-native-service.md)
- [AtomVM poller election origin](milestones/2026-11-25-atomvm-poller-origin.md)
- [AtomVM scheduler wake order](milestones/2026-11-25-atomvm-scheduler-wake-order.md)
- [AtomVM poller election and mutex wait overlap](milestones/2026-11-25-atomvm-scheduler-handoff-overlap.md)
- [AtomVM scheduler handoff profile](milestones/2026-11-25-atomvm-scheduler-handoff.md)
- [AtomVM scheduler contention](milestones/2026-11-25-atomvm-scheduler-contention.md)
- [AtomVM CQ wake comparison](milestones/2026-11-25-atomvm-reactor-wakes.md)
- [AtomVM scheduler performance](milestones/2026-11-25-atomvm-scheduler-performance.md)
- [AtomVM whole-node shutdown](milestones/2026-11-25-atomvm-node-shutdown.md)
- [AtomVM cooperative deployment retirement](milestones/2026-11-24-atomvm-cooperative-retirement.md)
- [AtomVM deployment retirement](milestones/2026-11-24-atomvm-deployment-retirement.md)
- [AtomVM fixed native schedulers](milestones/2026-11-24-atomvm-native-schedulers.md)
- [Picolibc worker profile](milestones/2026-11-24-c-worker-libc.md)
- [C read/write lock qualification](milestones/2026-11-24-c-native-rwlock.md)
- [C mutex and condition qualification](milestones/2026-11-24-c-native-sync.md)
- [Restricted C worker qualification](milestones/2026-11-24-c-native-workers.md)
- [AtomVM single-scheduler semantic qualification](milestones/2026-11-24-atomvm-semantics.md)
- [AtomVM M2 qualification](milestones/2026-11-24-atomvm.md)
- [Native C runtime M1 qualification](milestones/2026-11-24-c-runtime.md)

- [Async-syscall demonstration](milestones/async-syscall-demo.md)

When a report produces a durable invariant, copy that invariant into the
appropriate reference document and link back to the report as evidence.
