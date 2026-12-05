# Official BEAM minimal kernel boot — 2026-12-05

Native AArch64 BEAM now boots the actual OTP kernel application in minimal mode.
Its supervisor tree runs code loading, read-only release files, headless output
and logger supervision/proxy together. The final signed two-vCPU QEMU campaign
passes **12 fixtures and three negative controls**, including a survivor after
BEAM's deliberate abort. Five expected output/logger records and eleven unique
process-local cleanup records execute. M5 remains in progress.

## Executed application and service tree

OTP 29.1.2 remains pinned at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`.
The [builder](../../../ports/erts/build-boot-probe.py) checks upstream Git blobs,
rebuilds the official interpreter core and embeds deterministic modules. Actual
init interprets a signed embedded script, starts the image loader, logger server
and unmodified application controller as kernel processes, then calls
`application:start_boot(kernel,permanent)`. The application specification derives
from the pinned full `kernel.app.src`, version 11.0.4.

The [kernel patch](../../../ports/erts/otp-29.1.2-kernel-probe.patch) selects native
stdout/stderr bridges and removes command-shell initialization. All ten child
specifications in the actual minimal supervisor branch remain: code server,
standard error, file server, on-load helper, signal manager, user, logger
supervisor, configuration, reference counts and safe supervisor. Nine essential
children are live after startup; the empty on-load helper finishes normally.
The internal Erlang signal event manager has no Unix signal producer. Optional
terminal-user selection rejects; no peer process or interactive stdin is started.

The [probe](../../../ports/erts/tests/knytos_kernel_probe.erl) checks actual
application registration and child identities. It runs the real `code:start_link`
wrapper, then loads a previously unloaded module through `code:load_file`; its
function returns `{from_code_path,42,1764}`. Public file APIs read immutable image
bytes and configuration, and close an explicit file handle with its exact normal
terminal monitor. Existing file-I/O and cursor loops retain their ownership rules.
This exercises minimal kernel startup; it does not start the stdlib application
or a complete `erl_start` release. The minimal boot uses interactive code-server
mode, despite its authenticated embedded image source.

## Headless output and logger integration

The existing output bridges become kernel children and the probe's group leader.
Input returns `enotsup`. The actual logger supervisor starts its watcher and proxy.
An isolated [trace patch](../../../ports/erts/otp-29.1.2-system-logger-probe.patch)
permits upstream internal-PID system-logger registration while retaining the
native trace-ready guard and upstream PID validation. The default component
export and legacy capsules do not receive that patch.

Startup uses primary logger level `none`; bounded native boot diagnostics remain
available. After startup, warning level is enabled. The stateless native handler
publishes a fixed `logger_formatter` configuration: explicit level/message
layout, depth 20, multiline output and time offset zero. It avoids legacy
error_logger defaults, timestamp rendering and regex newline folding. Unsupported
formatter replacement rejects without changing the existing handler. Output
failure raises into the logger framework rather than silently succeeding.

The host requires exactly these records, with no `removed_failing_handler`:

| Native route | Body |
| --- | --- |
| INFO `erts.stdout` | `beam_kernel_stdout 42` |
| ERROR `erts.stderr` | `beam_kernel_stderr 43` |
| INFO `erts.stdout` | `warning: beam_kernel_logger 44` |
| ERROR `erts.stderr` | `error: beam_kernel_logger_error 45` |
| INFO `erts.stdout` | `warning: beam_kernel_proxy 46` |

A correlated query to the exact logger proxy confirms asynchronous processing
before termination. Stream severity follows the existing compatibility routes;
the original OTP level stays in the body. General formatter/report behavior,
complete severity translation, pressure, persistent sinks and network publication
remain open. Native request tracing rejects instead of pulling in terminal groups.

## Heap capacity and allocation ownership

Preloading and starting the combined service graph exhausted the old contiguous
heap window. The trusted [kernel campaign policy](../../../crates/catten/src/resource_policy/erts_kernel.rs)
provides a 16 MiB initial capacity and per-domain heap backing ceiling. Default
and ordinary deployment-campaign policies keep their original limits. The new
reserved window starts at `0x10000000` and supports at most 64 MiB. Both heap
windows remain excluded from ELF segments. The kernel captures capacity before
publication; the launch header already carries heap base and size, and the
runtime now honors that base. Heap faults retain the existing exact-generation
backing owner, principal sponsorship, mapping transaction and aggregate RAM
admission. Virtual capacity is not advance physical allocation or a quota bypass.

The larger capsule starts at `0x900000`, with distinct RX/R/RW segments and the
normal signature, W^X, stack and reserved-range checks. Its fresh C runtime is
built through the normal service-worker builder. The public C header and bridge
object must match the frozen SDK byte for byte; the qualified platform export
remains untouched. Historical capsules retain that original SDK and must run
with the ordinary legacy heap policy.

Native ERTS aligned allocation now requests exact byte lengths directly from the
Rust boundary. The C11 bridge still enforces its alignment-multiple rule. For
large alignments, a Rust owner retains the exact data layout and separate
fallibly prepared metadata; failed metadata preparation drops the unpublished
data owner. Fixed hash buckets index these owners without a resource-count cap.
Release detaches under the allocation-list guard and drops data/metadata after
unlock. Resize copies header fields under that guard, preserves the original on
failure and releases it only after replacement succeeds. Terminal bulk release
still requires all C borrows, workers and exit hooks to have ended.

The kernel profile also enables the actual shared long-lived allocator with
16 KiB carriers. Existing guards against thread specialization, tagging,
migration and fixed-pool use remain. These changes reduce alignment waste and
permit the larger service graph; they do not qualify general GC or allocator
failure recovery.

## Validation and artifact identities

The [final result](../../plans/evidence/erts-kernel-boot/kernel-pass-run-result.json)
and [serial capture](../../plans/evidence/erts-kernel-boot/kernel-pass-serial.txt)
record twelve passing fixtures, three controls and the exact BEAM verdict
`{knytos_beam_kernel,minimal,1764,boot_pass}`. The controls reject C TLS, an
unsupported Unix `open` import and a modified signed image. BEAM executes in
ASID 28 and deliberately aborts; the following C survivor runs in ASID 29.
The same-ASID ERTS terminal diagnostic and kernel abort are required, not just
an Erlang verdict. Eleven unique local cleanup records cover boot helpers,
completed on-load/application helpers, explicit file/cursor lifetimes and the
watchdog. They grant no final process-refcount, native join or physical-release
receipt. Init, code, controllers, supervision trees and native participants retain
domain lifetime through abort.

| Artifact | SHA-256 |
| --- | --- |
| Unsigned ELF, 3,767,040 bytes | `6495fe7d53a0c2f8a17bb12ca01f91afb979df3f728fa9bc3789e5ede89b23ab` |
| Kernel probe BEAM | `c490970f0a548aff3cd1ce34b6d4db035f38416d7e3642ef2b2085a40a2af269` |
| Refreshed native C archive | `6ae9364beb5ec73fb8288b7a95b60e20151891b006ee1a0735759f6c3520b6f0` |
| Prior file capsule, reproduced unchanged | `13257136e81ff94b16a6ca4cc94ea63c2249136ea0fc6ed89df1afc98a7bea05` |

An independent [fresh build](../../plans/evidence/erts-kernel-boot/fresh-build-result.json)
reproduces the kernel ELF, probe and runtime archive. The full campaign ran
separately afterward, without concurrent native runtime builds. Build records
capture source, object, dependency, SDK, tool, linker and generated-module
identities. Rust uses `nightly-2026-11-14`; QEMU is 11.1.3, with two Cortex-A710
vCPUs, 512 MiB RAM and a 64 MiB data disk.

The [final aligned system-allocation campaign](../../plans/evidence/erts-kernel-boot/allocator-final-run-result.json)
passes thirteen fixtures and three controls with the refreshed provider archive and normal 4 MiB heap policy.
It checks exact requested lengths, alignment, successful growth, injected backend
failures, preserved originals, worker operation and two retained allocations
released at exit. Its export record explicitly identifies the replacement archive;
other component identities remain inherited from the immutable qualified export.

Host checks pass: 22 C-runtime tests including concurrent resize on four
alignments; launch unit/integration/doc tests; the five-profile policy harness
including rejected floors; eleven resource-inventory tests; and root rustfmt.
An attempted root-configured host Cargo invocation failed with duplicate `core`
lang items from build-std configuration. The successful host suites use the pinned
toolchain from outside the root target configuration and isolated target output.

Build and run commands (replace `BASE` with the immutable qualified math-BIF
export and choose new output directories):

```sh
python3 ports/erts/build-boot-probe.py --platform-build BASE --output BUILD --workload kernel
python3 ports/libc/run-tests.py --erts-boot-probe-elf BUILD/beam-boot.elf --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 --resource-policy crates/catten/src/resource_policy/erts_kernel.rs --output RUN
```

## Preceding captures and acceptance changes

The [evidence directory](../../plans/evidence/erts-kernel-boot/README.md) retains
failures independently of passing repeats. Experiment labels identify the exact
build/result/serial records; they do not establish causal explanations by themselves.

| Label | Observation |
| --- | --- |
| `layout-rejection` | Initial linked image overlaps the legacy heap; host ELF check rejects before execution. No completed build manifest exists. |
| `heap-failure` | 4 MiB system allocation fails during preload, requested 70,072 bytes. |
| `selective-pools`, `utility-pools` | Shared-pool experiments at 4 MiB still fail, requested 70,096 and 141,264 bytes. |
| `selective-window`, `system-window` | Legacy 5 MiB window still fails, requested 67,664 and 33,256 bytes. |
| `long-lived-window`, `small-carriers` | Reduced preload set and carrier experiments still fail, requested 24,239 and 69,488 bytes. |
| `aligned-owner`, `exact-alignment` | Separate metadata and exact byte allocations at the legacy ceiling still fail, requested 37,669 and 33,792 bytes. |
| `ceiling-rejection` | Extended layout initially violates an old compile-time ceiling assertion; no guest executes. |
| `extended-startup` | Larger heap completes preload; failed startup rolls back and reaches the unresolved native fault below. |
| `proxy-rejection` | Quiet startup exposes `failed_to_start_child,logger_proxy,badarg`; native system-logger guard rejects the proxy PID. |
| `formatter-failure` | Kernel boots, but default handler is removed during logging. Original result says passed under the earlier verdict-only acceptance; it fails the final five-record criterion. |
| `focused-pass` | Fixed native formatter, proxy and headless routes pass focused acceptance. |
| `fixture-bound-failure` | Full campaign stops at C memory exhaustion fixture: its 96 × 64 KiB bound assumes the ordinary heap. BEAM does not execute. |
| `kernel-pass` | Fixture bound now covers the supported 64 MiB maximum; full final campaign passes. |

The fixture change preserves exhaustion, ENOMEM, release and zero-live-block
assertions. It does not relax allocation acceptance. The final runner additionally
requires all five log records and rejects a removed default handler; an early
same-ASID abort without a verdict now fails promptly.

## Unresolved startup-rollback fault

The `extended-startup` capture records:

```text
FATAL EL0 DATA/INST ABORT: ASID=18 ESR=92000007 ELR=9baccc FAR=2a0
```

Its unsigned ELF SHA-256 is
`943f5098a3b10e02fee785aa11efde298c2b111bdd9512f3ecf9ba1bcc18b015`.
The ELF symbol table maps PC `0x9baccc` to
`erts_proc_sig_queue_try_enqueue_to_buffer`, offset `0x64` from start `0x9bac68`.
The capture follows failed kernel startup and rollback with startup logging
enabled. There is no captured failing receiver/register state sufficient to
identify the causal mechanism. The later quiet-startup experiment exposes a
proxy registration rejection; it does not prove that rejection explains the
native fault. Corrected registration and passing boot do not close this incident.

Full release/stdlib boot, general process/GC failure cleanup, that rollback path,
writable storage, drivers/NIFs/sockets, multiple normal schedulers and coordinated
VM/native shutdown remain acceptance gates. No Unix signal backend is introduced.
