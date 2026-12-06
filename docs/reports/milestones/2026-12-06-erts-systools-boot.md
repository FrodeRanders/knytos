# Native BEAM standard OTP release scripts — 2026-12-06

Packaged services now boot from unmodified output of pinned OTP release tooling,
replacing the handwritten boot-command generator. The full two-normal-scheduler
library-bundle campaign passes **12 fixtures and three controls**. The default
one-normal-scheduler active dependency bundle also passes, including startup
warnings and signed environment handling. Both finish signed forced replacement
with a C successor. M5 remains open.

## Standard generation and native execution

The host helper writes `start.rel` from the validated application/version graph,
then invokes unmodified `systools_make` and `systools_lib` compiled from pinned
OTP 29.1.2 sources. Source/header Git blobs and SHA-256 identities are checked
before use and recorded in `boot_tools`. The helper retains `start.rel`,
`start.script` and `start.boot`; it does not rewrite generated commands or
execute application callbacks. The image embeds the exact generated boot bytes.
`service_boot_image` records `generator: otp_systools_make`, release/script/boot
hashes and byte counts. Legacy custom-generator manifests reject explicitly.

The release targets pinned ERTS 17.1.1, kernel 11.0.4 and stdlib 8.1.1. Host
tool compilation still uses the recorded host OTP runtime/compiler; this does
not substitute host library versions into the release. Standard release
metadata checks follow bundle validation. A host control removes a required
application description and observes rejection without a generated boot file.
Synthetic callback modules fail if executed; successful generation/inspection
does not call them. All eleven host test groups pass. Four existing native service
fixture resources now include the standard description field and pass release
generation with isolated host helpers. Completed native output directories
contain target-patched kernel/file modules and must not be added to a host VM
code path for ad hoc helper runs.

Actual native init executes the standard mandatory-module, `$ROOT` path,
`kernel_load_completed`, kernel-process and application-load/start commands.
Four additional pinned preloads supply `erl_eval`, `erl_lint`, `error_logger`
and `heart`. No `-heart` flag is supplied; upstream heart startup returns
`ignore` without opening a Unix port. Minimal mode switches later application
module loading to demand loading. The standard script's complete module lists
and `preLoaded` metadata do not imply that every listed module is implemented.

The kernel specification selects warning-level native logging from startup.
The script remains standard; the native backend and minimal kernel adaptations
remain explicit. This does not qualify full `erl_start`/static-NIF startup,
arbitrary external rebar release import, distribution or unrestricted libraries.

## Deployment image and diagnostic symbols

The additional early modules make the unstripped executable exceed the unchanged
4-MiB artifact ceiling. Service builds retain `beam-boot.debug.elf`, then link
`beam-boot.elf` with `--strip-all` for signing and deployment. The builder requires
exact equality of every PT_LOAD tuple and loaded byte between these images,
then runs the ordinary ELF checks. `diagnostic_elf` retains the diagnostic
identity, size and equality result.

This removes approximately 434 KiB of nonloaded symbol metadata; runtime code,
data, BSS extents, addresses and segment permissions remain identical. It does
not reduce the VM's memory requirement or relax admission. Independent controls
alter a loaded byte and a segment permission; both fail the equivalence check.
The standard `.script` term is independently checked against the decoded `.boot`
term, including kernel-load completion, heart startup, `$ROOT` paths and exact
application order/types. No custom boot-wrapper apply command remains.

## Native campaigns and failure diagnostics

The two-scheduler campaign starts the library-only `value_library` before its
active client, autoloads the library and completes 100 calls. Its exact record is:

```text
library_client ready sum=10100 calls=100 checksum=343400 master=none
```

The default one-scheduler campaign uses signed `COUNTER_OFFSET=17`, starts the
counter before its active client and verifies 200 calls across both callbacks.
It checks these four records, including warning routing active during boot:

```text
counter_service ready total=5088 env=17
warning: counter_service started
counter_client ready dependency=5088 total=6088
warning: counter_client started
```

Both runs require the boot-file path/identity observation, six distinct native
system-process publications and exact kernel retirement receipts before the
generation-2 C successors. Receipts bind ASID 28 or 18, root generation 1 and
principal `0xa4497f1c63450bbf`, with `acknowledged=false forced=true`. The full
campaign additionally verifies the independent C survivor. These remain forced
domain-retirement observations, without cooperative shutdown or native joins.

An invalid signed `COUNTER_OFFSET` deliberately fails startup. The initial
control reached `{application_not_running,counter_service}` and aborted before
the asynchronous logger emitted the underlying error. That diagnostic race is
preserved alongside its two earlier passing campaigns. The final service-only
adaptation of internal `application:start_boot/2` synchronously displays
`{knytos_beam_service_failed,application,start,Application,Error}` and aborts on
its returned error. It changes neither ordinary `application:start/1,2` nor the
generated script. The root's independent running/master/path checks remain.

The final invalid-environment control records `counter_service`, phase `start`
and `badarg` before abort, with no service-ready marker or successor. Its campaign
result intentionally remains `failed`. This synchronous record confirms native
log acceptance, not remote delivery, durability or completed cleanup. The
earlier startup-rollback signal-queue incident remains open; this distinct
control does not establish its cause or qualify all startup rollback.

One unexecuted intermediate build rejected a malformed patch hunk before
linking. Its command ledger, patch and error output are retained separately;
the corrected hunk was dry-run checked and applied with `--fuzz=0` in the final
builds. No native execution is attributed to that incomplete build.

## Reproduction and evidence

Use the existing [library-client/value-library](../../../ports/erts/examples/)
or counter-client/counter examples, compiled as described in the manual:

```sh
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --normal-schedulers 2 --boot-timeout-ms 10000 \
  --application-dir /path/to/library-client/ebin \
  --dependency-dir /path/to/value-library/ebin --output /tmp/erts-systools-build
python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-systools-build/beam-boot.elf \
  --erts-service-record 'library_client ready sum=10100 calls=100 checksum=343400 master=none' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --output /tmp/erts-systools-run
```

For the default scheduler profile, omit the scheduler option, supply counter
and counter-client inputs, add `--erts-boot-probe-only`, signed
`--erts-service-env COUNTER_OFFSET=17` and the four expected records above.
For rejection, use the same executable with `COUNTER_OFFSET=invalid` and no
expected success records. Each output directory must be new.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Final two-scheduler deployment | 3,848,704 | `7c56c58e969dc4ca5410c4ca39c12a247dd1ca6b06add2409312949e7a112de8` |
| Final two-scheduler diagnostic | 4,293,168 | `6e72e471131426291dd451f9b3d9e61bb4f926e4977dbea06e3762a276db6d1f` |
| Final one-scheduler deployment | 3,848,688 | `d00fbf64270ee4cecbba6c4ff5d373bfd68e8a4eaf39562af8d2fe1f959efce9` |
| Final one-scheduler diagnostic | 4,292,872 | `b902bc19a182f2e86f52133c78150b27f7c8d1cbff120157f840b4da8e41e934` |

The [evidence directory](../../plans/evidence/erts-systools-boot/) retains input
compilation ledgers, all native build/command and execution results, standard
release/script/boot bytes, host/artifact controls and lossless serial JSON line
arrays with original and normalized identities. Earlier diagnostic-race captures
and the incomplete patch build remain separate. Root source coverage resolves
consumed bytes to current sources or the retained earlier builder; pinned
upstream sources and binaries remain identified by the manifests and qualified
export ledger. The SHA-256 ledger covers each evidence file except itself.

OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. Native campaigns
use QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, a 64-MiB disk, `time=call`
and the trusted `erts_kernel.rs` policy. Participant capacity eight, signed
eight-thread/64-stack-page limits, 16-MiB heap policy and 4-MiB artifact ceiling
are unchanged. No Rust, C-runtime ABI or resource policy changed. Python
compilation, source/hash, ELF-equivalence and whitespace checks pass;
OTP/Picolibc checkouts are clean. The 285-page manual was rebuilt and affected
pages visually reviewed.

Full release import and VM startup, broader failure/library/pressure coverage
and orderly native shutdown remain open. Hardware-derived initial node/VM
sizing remains optional follow-up, without live VM resizing in this checkpoint.
