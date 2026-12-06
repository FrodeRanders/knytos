# Native BEAM library-only dependencies — 2026-12-06

The service packager now accepts library-only dependencies alongside active OTP
applications. The service root still requires an application callback. A signed
two-normal-scheduler capsule starts an ordinary library application without an
application master, autoloads its module and completes 100 server calls using
that module. The full native campaign passes **12 fixtures and three controls**.
M5 remains in progress.

## Resource and lifecycle contract

The [host validator](../../../ports/erts/knytos_package.erl) accepts an omitted
`mod` entry or `{mod,[]}` for a library dependency, matching the pinned OTP
application controller. This bounded profile requires an empty `registered`
list for such dependencies. Active applications retain the existing callback
membership and `start/2`/`stop/1` export checks. A library-only root, malformed
callback specifications and registered library declarations reject.

The complete dependency closure still declares kernel/stdlib and is validated
before native construction. File capture, module identities, namespace
exclusions, deterministic dependency order, collisions, cycles, reachability,
eight-application capacity and the 48-file/900-KiB bounds remain enforced. Ten
host test groups pass, including both library resource forms, a shared library
dependency, active-root enforcement and malformed-callback controls. Validation
does not run application callbacks or library functions on the host.

Build metadata uses an explicit JSON null `callback` for libraries and a string
for active applications. Generated guest metadata distinguishes `library` from
`{callback,Module}`; it does not invent a callback name. The
[service boot module](../../../ports/erts/knytos_service_boot.erl) checks that
every supplied application is running. It requires a live master and expected
callback image path for active applications, or no master and an empty OTP
`mod` key for libraries. Library modules load on demand.

The upstream application controller owns library loaded/running metadata. No
synthetic master, new native participant or polling process is added. Exact
init and active-master monitors, the original startup deadline and watchdog,
and terminal domain-lifetime retention remain in place. Each supplied
application's load/start result is now checked in the boot script. A rejected
result reports the application, phase and reason before terminal abort rather
than proceeding to an indirect readiness failure.

## Native execution and regression

The [library resource](../../../ports/erts/examples/value-library/src/value_library.app.src)
declares one pure module, a default scale of two and no `mod`. The
[active client](../../../ports/erts/examples/library-client/src/library_client.erl)
checks that the library is running with no master and its module is initially
unloaded. The first call autoloads the module from
`/capsule/lib/value_library-1/ebin/value_library.beam`; its application environment
scales the sum 1..100 to 10100. One hundred calls through the client's actual
gen_server compute the checksum 343400. Native ASID 28 emits:

```text
[log level=INFO id=erts.stdout] library_client ready sum=10100 calls=100 checksum=343400 master=none
{knytos_beam_service,library_client,started}
```

The two-normal-scheduler image uses the previously qualified fixed profile;
this workload adds no scheduler-placement or scaling claim. Both applications
remain running until signed replacement. The exact retirement receipt binds
ASID 28, root generation 1 and principal `0xa4497f1c63450bbf`, with
`acknowledged=false forced=true`, before descriptor generation 2 launches the
C successor. That successor and the full campaign's independent survivor pass.

The existing counter/client bundle is rebuilt with the default one-normal-
scheduler profile and the new active-application metadata. Its focused campaign
passes one fixture and the signature control, including the signed C successor.
The two active masters remain monitored; native output confirms the existing
5088/6088 results with `COUNTER_OFFSET=17`. No library dependency is reported in
that regression's manifest or execution record.

A separate one-scheduler rejection image supplies `[reject]` instead of `[]`
as the root's callback arguments. The real application master returns the
resulting `function_clause` failure. The boot wrapper emits:

```text
{knytos_beam_service_failed,application,start,library_client,{error,{bad_return,...}}}
```

It then aborts without a service-ready marker or a successor launch. This
control's campaign result intentionally remains `failed`; the evidence checker
requires that rejection and distinguishes it from the passing campaigns. The
already-started library/controller/VM graph stays owned until domain abort.
There is no native EL0 fault in this capture; it does not close the separate
historical startup-rollback incident or qualify arbitrary failure cleanup.

## Preserved earlier failures

The first campaign could not start QEMU because the sandbox rejected its local
QMP Unix socket bind (`Operation not permitted`). Its failed result and QEMU
diagnostic are retained separately; no BEAM workload ran in that attempt.

The next campaign launched the earlier library image but aborted before
readiness. Its original diagnostic is:

```text
{knytos_beam_service_failed,error,{badmatch,false},[{knytos_service_boot,'-boot/0-lc$^3/1-1-',2,[]},...]}
```

The serial evidence retains the complete stack. The example had incorrectly
expected `undefined` from `code:is_loaded/1`; an unloaded module returns `false`.
The corrected example and explicit boot load/start result checks precede the
passing campaign. Earlier source bytes, input/build identities and failed serial
remain separate from the passing repeat. This was an ordinary Erlang startup
failure, with terminal abort, not an observed native signal-queue fault.

## Artifacts and reproduction

OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. Qualification
uses QEMU 11.1.3, two Cortex-A710 guest logical processors, 512 MiB RAM, the
64-MiB development disk and the trusted `erts_kernel.rs` resource policy.
Thread capacity eight, per-thread 64-page stack admission, `time=call`, the
16-MiB heap policy and 4-MiB artifact ceiling are unchanged.

| Unsigned artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Final library bundle, two normal schedulers | 4,087,328 | `fa95f2eeb2954150f585200ddfb35818e611c03feebdfd849de72f69744757bc` |
| Active dependency regression, one normal scheduler | 4,091,128 | `f155f154c82db7f4d0391121ba3f359ae1ce48ef80cc0b009dc9a673c841bb82` |
| Earlier failed library bundle | 4,087,328 | `a836246289b401cc919011a52347699ded46feaee4d1895171449c8a42d66653` |
| Deliberate callback rejection, one normal scheduler | 4,087,032 | `e79b905a47cfb788370c5ffb48cae5f3d7c5fbbb24d0eb5beed1b6b35dfd543e` |

Compile the library and client examples into separate `ebin` directories and
copy their `.app.src` resources to matching `.app` filenames. Then:

```sh
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --normal-schedulers 2 --application-dir /path/to/library-client/ebin \
  --dependency-dir /path/to/value-library/ebin \
  --output /tmp/erts-library-build
python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-library-build/beam-boot.elf \
  --erts-service-record 'library_client ready sum=10100 calls=100 checksum=343400 master=none' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --output /tmp/erts-library-run
```

The [evidence directory](../../plans/evidence/erts-library-dependencies/) keeps
build commands/manifests, example source and bytecode identities, campaign
results, original-failure diagnostics and serial as lossless JSON line arrays
(CRLF-to-LF normalization only). Source coverage resolves root input hashes to
current or retained earlier bytes. Upstream source/object/archive identities
remain in the complete manifests and their pinned qualified-export ledger;
executables and dependency trees are identified rather than committed.

Python compilation and whitespace checks pass. The updated manual is rebuilt
and its changed pages visually reviewed. No Rust code or native ABI changed.
This checkpoint does not qualify library unload/restart, arbitrary OTP modules,
full release boot, sustained SMP pressure, cooperative VM shutdown or native
joins. Forced replacement remains separate from orderly stop. The earlier
startup-rollback signal-queue incident remains unresolved. Connection inheritance
remains deferred until after the Erlang/OTP work.
