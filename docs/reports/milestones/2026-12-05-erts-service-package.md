# Native BEAM service packaging — 2026-12-05

The native builder now accepts a supplied precompiled application directory:
`--workload service --application-dir EBIN`. It produces a self-contained
AArch64 executable that boots the actual minimal kernel, stdlib and application,
then remains running. No builder edit or application-specific probe is required.
The supported profile is one application with kernel/stdlib dependencies.

The final signed two-vCPU campaign passes **12 fixtures and three controls**,
with an additional signed C successor after forced replacement of the live VM.
The counter example performs 100 additions, reads a signed launch environment value
and logs the expected result 5088. A separate boot-watchdog rejection is observed
and preserved with its original failed runner result. A fresh service build and
the preceding finite release capsule both reproduce their expected bytes.

## Captured application inputs

The [capture adapter](../../../ports/erts/package_ebin.py) accepts one `.app` and
1..47 BEAM files, at most 900 KiB together and 64 KiB for the resource. It reads
each bounded regular file once through one descriptor, rejecting symlinks,
subdirectories, special files, unsupported suffixes and reserved runtime prefixes.
Validation, embedding and hashes use that captured copy, not a later pathname
read. This identifies the consumed byte set; it does not promise a simultaneous
snapshot of files being edited by another host process.

The [host validator](../../../ports/erts/knytos_package.erl) parses resource
terms and BEAM exports without executing application callbacks. It checks the
application/filename identity, bounded version, unique resource/environment keys,
registered names, exact declared module set, each BEAM module identity and
callback start/2 + stop/1 exports. Kernel/stdlib module names and registered names
cannot be shadowed. Included applications and start phases reject. Filenames use
a bounded ASCII identifier grammar; version characters cannot introduce paths or
Erlang source syntax. The host validator has a 30-second execution bound.

The output retains the exact `application-inputs` directory and
`packaged_application` metadata with per-file sizes/hashes, callback, modules,
version, boot budget and validator tool identity. Host compiler/validator and
repository input identities remain in the build ledger. The [example build
record](../../plans/evidence/erts-service-package/example-build.json) ties the
counter sources, deterministic compile command and copied resource to those
captured BEAM/resource hashes. Native SDK and dependency exports stay immutable.

No new capability API or kernel resource owner is introduced. Application code
shares its VM's admitted authority; packaging is not isolation between Erlang
processes. The existing 4 MiB signed artifact limit, immutable image bounds,
loader checks, trusted 16 MiB heap profile and backing admission remain intact.
The profile is already close to the executable-size ceiling.

## Native boot and persistent lifetime

The [service root](../../../ports/erts/knytos_service_boot.erl) uses the existing
native kernel/file/I/O/trace adapters and actual init script interpreter. It
starts the image loader, logger and unmodified controller, boots kernel/stdlib,
sets warning logging and loads/starts the supplied application. The callback
autoloads from its versioned image path. The example's two modules are assets,
not preloads.

A finite watchdog starts with this Erlang boot sequence after native interpreter
construction and preloading. The configured budget is 1..60000 ms, default 5000.
Readiness requires started init, a live kernel and application master, and the
callback's expected image path. Exact boot-worker and watchdog terminal monitors
complete before the ready marker. One monotonic deadline spans boot and watchdog preparation; readiness checks
it around watchdog stop and its terminal-monitor confirmation, so late stop delivery cannot admit expired startup.
The root then blocks on exact init/master termination monitors, retaining the complete running VM graph without periodic
polling. Boot timeout or later critical-process death diagnoses and aborts the
domain. There is no normal post-start abort or synthetic shutdown acknowledgement.

The [counter application](../../../ports/erts/examples/counter/src/counter_service.erl)
starts a supervised worker, reads OTP default 21 and `os:getenv("COUNTER_OFFSET")`
value 17, then adds 1..100. Its actual output is:

```text
[log level=INFO id=erts.stdout] counter_service ready total=5088 env=17
[log level=INFO id=erts.stdout] warning: counter_service started
{knytos_beam_service,counter_service,started}
```

The worker and supervisor stay live after that work. Input/terminal requests
remain unsupported. Application resource environment and signed native launch
environment stay distinct; there is no arbitrary sys.config or data-file import.
The default handler and existing ASID/aggregate-console routes remain in use.

## Signed replacement and observed retirement

The runner supplies repeatable `--erts-service-env` entries to the signed
descriptor and checks requested `--erts-service-record` bodies only in the
launched ASID's complete records. This is application-specific execution evidence;
the generic service marker alone is not a business-health contract.

Both signed executable versions coexist in the content-addressed image cache.
After readiness, qualification submits descriptor generation 2 under the same
nonzero principal, selecting a separately signed C successor. The service's
preselected grace is zero. The host requires exactly one preceding kernel
retirement receipt for the original ASID/principal, a positive captured root
generation, and `acknowledged=false forced=true`. Native terminal failures cannot
stand in for a live service awaiting replacement. The successor must launch
under the same principal and complete with zero remaining C allocations.

The [final result](../../plans/evidence/erts-service-package/final-run-result.json)
and [serial](../../plans/evidence/erts-service-package/final-serial.txt) record:

```text
{knytos_beam_service,counter_service,started}
[supervisor] deployment retirement completed asid=28 generation=1
  principal=0xa4497f1c63450bbf acknowledged=false forced=true
[agent] launched "erts-boot-probe" generation=2 asid=28
  principal=0xa4497f1c63450bbf
```

The retirement and launch records are line-wrapped above. The kernel receipt precedes successor launch.
ASID 28 is reused only after that observed retirement. The following independent
C survivor also runs. This qualifies the finite idle-service forced-retirement
path through existing kernel ownership, not cooperative ERTS shutdown,
application stop callbacks, native joins or active external-I/O cleanup.

## Artifact and validation scope

OTP remains pinned at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`.
The native runtime still has one normal scheduler and a fixed six-participant
cohort, with eight admitted threads and 64 stack pages per thread. The test
uses `time=call`, two QEMU Cortex-A710 vCPUs, 512 MiB RAM and the preselected
64 MiB disk. The three full-campaign controls reject C TLS, an unsupported Unix
import and signature tampering. All twelve fixture records pass; the C successor
is an additional execution inside the service record.

| Artifact | SHA-256 |
| --- | --- |
| Service unsigned ELF, 4,087,032 bytes | `c8e2b7fa902894fdbc83e09a7ca0e079106d76e25b76ee247ca0d76978575291` |
| Generic service root BEAM | `f7d07dc8c36a0aa0f7404b2c73f44564996aefe05bc9747dc18e5a529c3a450a` |
| One-ms watchdog ELF | `53e2f417d53f454e73bd8de4303d9c5e7d5501e13939a4f0d59b516214d496fb` |
| Reproduced preceding finite release ELF | `17e5d607642d0fa3a56e1df9dcbbe93dc41174d02868423732195836e5c02db4` |

The first exploratory run did not independently stamp its executing host tester;
its build manifest identifies the tester file at build time. The final campaign
uses the exact current tester identified by its final build input ledger.

The earlier full campaign is retained independently under `earlier-full`. A
final review added an absolute monotonic deadline around watchdog preparation,
stop and terminal-monitor confirmation so a late stop message cannot publish
expired readiness. The full campaign passes again on those final sources.

The independent fresh build reproduces service ELF, root BEAM and C runtime
archive hashes. Native builds/campaigns run sequentially to avoid shared Cargo
feature-output races. Four host test groups exercise capture immutability,
symlink/FIFO/directory/name/size/count rejection and real OTP resource/module
validation, including missing/mismatched modules, dependencies, callback exports,
environment duplicates and reserved registration. Four CLI controls reject
invalid mode/input combinations and out-of-range boot budgets before creating
output. Python parsing and diff whitespace checks pass. No Rust source changed.

The deliberate one-ms watchdog control prints
`{knytos_beam_service_failed,boot_timeout}`, followed by the same-ASID ERTS
terminal diagnostic, C runtime abort and kernel address-space abort. It prints
no started marker. The ordinary service runner correctly rejects it with
`service aborted before ready`; [its original result](../../plans/evidence/erts-service-package/watchdog-run-result.json)
remains `failed`. The separate [control disposition](../../plans/evidence/erts-service-package/watchdog-control.json)
records that this rejection was expected. No deadline was extended and no failed
result was relabeled as a passing native campaign.

The revised manual retains its EXPERIMENTAL label and now describes actual
precompiled-directory packaging and service deployment. The finite release probe
remains documented separately. The PDF rebuild resolves references; changed
chapter pages are rendered and visually inspected. A clean prerequisite export
was reused, not requalified from scratch in this step.

General multi-application/dependency packaging, full `erl_start` release boot,
periodic UTC refresh/time correction, sustained operation, wider library/GC
failure behavior, writable storage, sockets/NIFs/drivers, multiple normal
schedulers and coordinated native shutdown remain open. The earlier
startup-rollback signal-queue fault stays open; neither quiet startup nor this
passing service control explains it or qualifies general failure cleanup.
