# Native BEAM application dependency bundles — 2026-12-06

The service packager now accepts a root application and explicitly supplied
application dependencies. `--dependency-dir EBIN` is repeatable; the bounded
bundle contains at most eight applications, 48 files and 900 KiB. Host validation
rejects incomplete or ambiguous dependency graphs before building the runtime.
Actual native init starts the validated applications in dependency order and
the service root monitors every supplied application master.

The signed two-vCPU campaign passes **12 fixtures and three controls**. Two
separately packaged applications start, autoload their callbacks and complete
200 counter additions across the application boundary. Signed zero-grace
replacement produces the exact forced-retirement receipt before a successful
C successor, followed by the independent C survivor. The original single-app
path also passes its focused campaign. The one-millisecond startup control
rejects without readiness. This extends the
[single-application checkpoint](2026-12-05-erts-service-package.md); M5 remains open.

## Bundle boundary and startup

Each directory contains one resolved `.app` resource and its exact BEAM module
set. The existing per-resource 64 KiB limit, bounded filename/version grammar,
regular-file capture and OTP/runtime namespace exclusions still apply. The
[capture adapter](../../../ports/erts/package_ebin.py) enforces the application,
file and byte limits across the complete bundle. Duplicate application names
reject, including the same directory supplied twice. The capture identifies the
consumed bytes, not a simultaneous snapshot of actively edited host files.

The [host validator](../../../ports/erts/knytos_package.erl) checks each resource,
BEAM identity and start/2 + stop/1 callback exports. Every application declares
kernel and stdlib; other dependencies must name a supplied application. Missing
dependencies, duplicate dependency entries, cycles and unused supplied
applications reject. Modules and registered names must be unique across the
bundle as well as avoiding reserved OTP names. Included applications, start
phases and library-only applications remain unsupported.

Validation traverses dependencies deterministically and starts a shared
transitive dependency once. Directory argument order does not choose startup
order. It never executes application callbacks on the host. Seven host test
groups include a diamond graph, reversed directory order and rejection controls
for missing/self/cyclic/unused/duplicate identities and module/registration
collisions. Their synthetic callbacks deliberately fail if executed.

The output preserves `application-inputs/APP` directories. The build manifest's
`packaged_application` contains the root identity, startup-ordered `applications`
with per-file sizes/hashes and image paths, boot budget and validator identity.
This replaces the previous single-app metadata layout; no legacy layout is
generated. Each application has a distinct versioned read-only image path.

The [service root](../../../ports/erts/knytos_service_boot.erl) uses the existing
actual kernel/stdlib boot and normal controller load/start paths. Readiness
requires every supplied application to be running with a live master and its
callback loaded from the expected signed image path. The original single
monotonic startup deadline spans the whole bundle and watchdog termination.
After readiness the root blocks on exact init/master terminal monitors. It
retains the complete VM graph; no periodic polling, native cleanup owner or
cooperative acknowledgement is introduced.

## Native execution

The new [counter client](../../../ports/erts/examples/counter-client/src/counter_client.erl)
declares the existing counter service as a dependency. With signed launch
environment `COUNTER_OFFSET=17`, the dependency starts from OTP default 21 and
performs its original additions 1..100. The client verifies 5088, performs 100
additional calls adding ten, checks 6088 and starts its own gen_server. Native
output from ASID 28 is:

```text
[log level=INFO id=erts.stdout] counter_service ready total=5088 env=17
[log level=INFO id=erts.stdout] warning: counter_service started
[log level=INFO id=erts.stdout] counter_client ready dependency=5088 total=6088
[log level=INFO id=erts.stdout] warning: counter_client started
{knytos_beam_service,counter_client,started}
```

Both applications remain live until the runner replaces the VM. The exact
kernel receipt records ASID 28, root generation 1, principal
`0xa4497f1c63450bbf`, `acknowledged=false forced=true`. It precedes the C successor
launch under that principal and descriptor generation 2. The successor reuses
ASID 28 after retirement and exits successfully with zero remaining C allocations.
The following independent C survivor also succeeds. The existing runner supplies
the signature, environment, exact-ASID record and receipt checks unchanged.

The actual native workload has two custom applications. Transitive/diamond
graph ordering is qualified by host controls; this run does not exercise an
eight-application native load or application-master failure injection. Forced
replacement qualifies idle domain retirement, not orderly OTP shutdown,
native joins, active-I/O cleanup or sustained service operation.

## Artifacts and reproduction

OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. The guest
retains one normal scheduler and the fixed six-participant native cohort, with
eight admitted threads, 64 stack pages per thread and `time=call`. The campaign
uses the trusted `erts_kernel.rs` resource policy, QEMU 11.1.3, two Cortex-A710
vCPUs, 512 MiB RAM and the preselected 64 MiB disk. Neither kernel admission nor
the 4 MiB signed artifact ceiling is enlarged.

| Artifact | SHA-256 |
| --- | --- |
| Two-application unsigned ELF, 4,087,032 bytes | `42dd2d8464e23da0fdf297f9de078a7fd82c045a6c47ad428a3f6c3e8d50ba2a` |
| Generic service root BEAM | `f7d65ead4c1f5e235967019596ec442d918e3706e0560c8a0df376fd2aec6519` |
| Single-application regression ELF | `c6ee2b2844cf57b2406c5e96ede0ca6e3d7841602b44f7d0289d69d78ff7a6d7` |
| One-ms watchdog ELF | `2df0dab717fbe47abe2222b2c3e1efecc2fac909fe51cbf8c7d4f5d886f7a759` |

The [evidence directory](../../plans/evidence/erts-service-dependencies/)
contains build commands/manifests, example source and bytecode identities, full
runner results, serial captures, host controls and source/hash coverage. The
expected watchdog rejection retains its original `failed` runner result beside
a separate expected-rejection disposition. Same-ASID diagnostics show
`{knytos_beam_service_failed,boot_timeout}`, ERTS terminal exit -2, C abort and
kernel abort of ASID 18, with no ready marker. Serial normalization is limited
to CRLF-to-LF and records both original and stored identities.

The [manual chapter](../../manual-v2/chapters/23-erlang-applications.tex) gives
compilation and deployment steps for both examples. After compiling their
directories, the bundle build is:

```sh
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --application-dir /path/to/counter-client/ebin \
  --dependency-dir /path/to/counter/ebin \
  --output /tmp/erts-dependency-build

python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-dependency-build/beam-boot.elf \
  --erts-service-env COUNTER_OFFSET=17 \
  --erts-service-record 'counter_service ready total=5088 env=17' \
  --erts-service-record 'warning: counter_service started' \
  --erts-service-record 'counter_client ready dependency=5088 total=6088' \
  --erts-service-record 'warning: counter_client started' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --output /tmp/erts-dependency-run
```

The original single-app focused campaign passes one fixture, signature-tamper
rejection and the signed successor. Python compilation and diff whitespace
checks pass; dependency checkouts remain clean. No Rust source changed. The
manual was rebuilt and the changed pages visually reviewed.
A fresh bundle build reproduces the unsigned ELF, service-root BEAM, runtime
archive and ERTS archive hashes exactly. Native Cargo builds and campaign
fixture builds were serialized; a subsequent native build overlapped only the
already-running QEMU guest, after its build and input capture had completed.

Library-only applications, broader OTP modules, package fetching, rebar/release
import, full `erl_start` boot, writable storage, sockets/NIFs/drivers, multiple
normal schedulers, sustained timer/UTC correction and coordinated native shutdown
remain open. The earlier startup-rollback signal-queue fault remains unresolved.
