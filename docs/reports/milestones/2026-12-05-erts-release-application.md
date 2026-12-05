# Official BEAM image-loaded application — 2026-12-05

Native BEAM now boots the real minimal kernel and stdlib applications, then
runs a supervised application loaded from signed `.app` and BEAM files.
Two application cycles complete 200 calls, ordered stop callbacks, timer
cancellation and unload/reload checks. Seven exact output/logger records and
21 unique process-local cleanup records execute. The final signed two-vCPU
campaign passes **12 fixtures and three negative controls**, including a C
survivor after BEAM's deliberate abort.

The manual adds Chapter 21, **Erlang Applications on Native BEAM**, with source
layout, bytecode compilation, native prerequisites, authenticated image building,
signed development deployment, configuration and log inspection. Its tested
recipe remains a finite example. A general packager, full `erl_start` release
boot and persistent-service/native lifecycle are still open M5 gates.

## Normal application resource and autoload paths

OTP 29.1.2 remains pinned at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`.
The new `release` workload uses the same native kernel/file/I/O/trace patches,
16 MiB trusted heap profile and fresh service-worker runtime as the preceding
kernel checkpoint. No new native backend or Rust resource owner is introduced.
The existing kernel workload remains separately selectable and reproduces its
previous unsigned ELF byte for byte.

The immutable release image has eight entries: three application/payload BEAM
assets, two data/configuration files and three application resources. The kernel
and stdlib resources derive from the pinned upstream sources with versions
11.0.4 and 8.1.1. The demo resource declares kernel/stdlib dependencies, callback,
modules, registered names, version and default `initial=41`.

Actual init executes the embedded script. After kernel starts, the script loads
the demo's `.app` through the unmodified application controller, which uses
`code:where_is_file`, primitive-loader reads, upstream encoding detection,
`erl_scan` and `erl_parse`. Starting the demo before stdlib rejects with
`{error,{not_started,stdlib}}`, leaving no master, supervisor, worker or loaded
demo module. The script starts stdlib and then starts the demo as temporary.
The pinned stdlib application has no start callback: application startup and
selected library functions execute, not every module listed in its resource.

The demo modules are image assets, not preloads. The actual upstream error
handler and code server autoload the callbacks from `/capsule/lib/knytos-1/ebin`.
The guest checks their loaded paths. The original signed image map, path limits,
read-only behavior and file/cursor owners remain in force. No host filesystem
or arbitrary module directory is exposed.

The additional pinned bootstrap modules are:

| Module | Upstream Git blob |
| --- | --- |
| `error_handler` | `65483124463cb918f358c5dc63e99089917f1022` |
| `epp` | `2ceca7739d925cd9552209ebf9a7bcb19c91137a` |
| `erl_anno` | `c47c3250cb3cb9d595f830fbc7ec3ae38d2e6f7f` |
| `erl_scan` | `fd370d146db4ffe98fafce5bbb669ca9eb726c0a` |
| `erl_parse` | `2ad9eb497a4c5a4364137fe5cff4a7c8ac73c913` |
| `erl_posix_msg` | `19e7b4e2c75b65a9d70f308c299082c1747375e5` |

## Application lifetime, output and rejection

The [probe](../../../ports/erts/tests/knytos_release_probe.erl) requires all ten
minimal-kernel child specifications and nine essential live children. Its
controller, init, real logger supervisor/proxy and headless routes remain active.
The root observer receives application start and worker-ready callbacks. Each
cycle performs 100 additions, verifies the contextual application environment,
monitors the exact worker/supervisor/master, stops the application and checks
prep_stop, worker termination and stop callbacks. Exact terminal monitors and a
cancelled timer precede the next application cycle. The initial values 41 and
73 produce final values 5091 and 5123, totaling 10214.

After both cycles the demo unloads. Reloading its resource restores the initial
value 41 and removes the runtime observer configuration. A missing application
resource returns `{"no such file or directory","knytos_missing.app"}` inside
an error result, without a loaded entry or master; the controller stays alive.
The kernel and stdlib remain started. Code remains loaded through domain lifetime;
application unload does not establish module purge or physical release.

The host requires exactly five INFO stdout and two ERROR stderr records:

| Route | Body |
| --- | --- |
| INFO `erts.stdout` | `beam_release_stdout 42` |
| ERROR `erts.stderr` | `beam_release_stderr 43` |
| INFO `erts.stdout` | `warning: beam_release_logger 44` |
| ERROR `erts.stderr` | `error: beam_release_logger_error 45` |
| INFO `erts.stdout` | `warning: beam_release_proxy 46` |
| INFO `erts.stdout` | `warning: beam_release_cycle 41 5091` |
| INFO `erts.stdout` | `warning: beam_release_cycle 73 5123` |

Both phase and cycle markers, a surviving default handler and 21 distinct local
cleanup PIDs are mandatory. The cleanup count extends the preceding kernel path
with two application lifetimes; it grants no final native worker join,
process-refcount, code purge or physical-retirement receipt. The containing
kernel/stdlib, controllers, image, code and native graph stay retained through
explicit abort. Input/terminal requests still reject. Persistent/network log
sinks and general formatter/report behavior remain unqualified.

## Validation and identities

The [final result](../../plans/evidence/erts-release-application/final-run-result.json)
and [serial](../../plans/evidence/erts-release-application/final-serial.txt)
record all twelve passing fixtures, three controls and
`{knytos_beam_release,2,200,10214,applications_pass}`. The controls reject TLS,
an unsupported Unix import and signature tampering. BEAM executes in ASID 28;
its ERTS terminal diagnostic and same-ASID kernel abort precede the C survivor
in ASID 29. QEMU 11.1.3 uses two Cortex-A710 vCPUs, 512 MiB RAM and the preselected
64 MiB disk. The native cohort still has one normal scheduler.

| Artifact | SHA-256 |
| --- | --- |
| Final unsigned ELF, 4,095,224 bytes | `17e5d607642d0fa3a56e1df9dcbbe93dc41174d02868423732195836e5c02db4` |
| Release probe BEAM | `a4eeab8bbe4bd23bbabf7e071034c2501e4c2feccd9ef674ca43186478321819` |
| Independent fresh ELF | `17e5d607642d0fa3a56e1df9dcbbe93dc41174d02868423732195836e5c02db4` |
| Reproduced preceding kernel ELF | `6495fe7d53a0c2f8a17bb12ca01f91afb979df3f728fa9bc3789e5ede89b23ab` |

The [fresh build](../../plans/evidence/erts-release-application/fresh-build-result.json)
also reproduces probe and runtime archive identities. Builds and native campaigns
run separately to avoid shared Cargo feature-output races. The runner rejects
manifests missing either release-resource selection or native log-I/O selection
before creating output or launching a guest. Those two controls and the manual
command checks are recorded in [validation](../../plans/evidence/erts-release-application/validation.json).
Python parsing and diff whitespace checks pass. No Rust source changed.

The manual's independent `erlc` command produces the exact two demo BEAM assets
embedded in the capsule. Its explicit prerequisite options pass the actual
configure parser/dependency checks. The complete prerequisite export was reused
from the qualified immutable math-BIF checkpoint, not rebuilt in this step;
reconstructing that export requires its own qualification repeat. The manual
states that boundary and does not present the host compile as an image import.
The full manual PDF rebuilds with resolved references; all five new chapter
pages are rendered and visually inspected. Existing unrelated full-book layout
warnings are outside this chapter's validation; the new chapter has no overfull
boxes. Command listings use the manual's monospaced style and ordinary hyphens.

## First failed run, preserved separately

The first guest completed kernel/stdlib boot, autoload and both application
cycles, then failed the missing-resource assertion. The selected bootstrap set
omitted the upstream error-message module:

```text
{beam_release_failure,error,{badmatch,{error,{undef,
 [{erl_posix_msg,message,[enoent],[]},
  {application_controller,make_appl,1,[]},...]}}},...}
```

This is an observed `undef` error result, not a native signal-queue fault. Its
unsigned ELF is
`d1e775917935adf27ed01469967d9d8e1a96c9a91a97048939762f871d55acc0`.
The [failed result](../../plans/evidence/erts-release-application/missing-diagnostic-run-result.json)
and separate serial/build/source records retain the original failure. Adding
pinned `erl_posix_msg` permits the ordinary missing-file response. The focused
repeat passes; the final campaign additionally requires seven exact log records,
21 cleanups and explicit dependency/resource rejection checks. No deadline was
extended to obtain a pass.

The earlier kernel-startup rollback signal-queue fault remains open, as recorded
in the [kernel report](2026-12-05-erts-kernel-boot.md#unresolved-startup-rollback-fault)
and current incident ledger. This passing workload does not qualify that path.
General release packaging, full `erl_start`/release boot, broader library and
GC/failure behavior, writable storage, sockets/NIFs/drivers, multiple normal
schedulers and coordinated native shutdown remain open.
