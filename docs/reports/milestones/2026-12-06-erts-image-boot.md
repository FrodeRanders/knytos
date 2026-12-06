# Native BEAM image-backed boot file — 2026-12-06

Packaged native services now acquire and decode an ordinary `.boot` file from
their signed immutable image through actual OTP `init`. The two-normal-scheduler
ETS campaign passes **12 fixtures and three controls**; the default
one-normal-scheduler library-client campaign passes its focused fixture and
signature control. Both reach readiness and complete signed zero-grace
replacement with a C successor. Missing and malformed boot-file campaigns abort
before readiness, as expected. M5 remains open.

## Boot path and retained state

The host-only `knytos_package:make_boot/0` helper serializes the already validated
dependency startup order, versioned absolute image paths, resolved kernel
resource and bounded headless startup commands. It does not execute application
callbacks. The builder embeds `/capsule/releases/1/start.boot` alongside the
application files; `service_boot_image` records generated and embedded byte
counts and SHA-256 identities. The containing executable signature protects
these bytes. This adds no separate file-signature or external update protocol.

The service-only image-boot patch adds `init:boot_image/3` over the existing
native init adaptation. It selects the immutable primitive-loader backend and
then runs normal `do_boot`: loader registration, root/bindir/boot argument
handling, `get_boot`, ETF decoding, script identity/name publication and script
evaluation. Image mode obtains its logical cwd from that backend. Absolute
paths are qualified here; boot-variable path expansion is not.

The service subscribes with `init:notify_when_started/1`, handles both pending
and already-started outcomes, and waits only for a pending notification. Before
readiness it checks `{started,started}`, the expected script ID and absolute
boot path, followed by its existing running-application/master/path checks.
The original monotonic boot deadline still covers these phases. The signed boot
bytes, decoded terms, init/controller/loader graph and active master monitors
remain retained for VM lifetime. Startup notification and file observations
grant no native join or physical-release authority.

This is a generated bounded boot script under `-mode minimal`, not an imported
`systools`/rebar release or full `erl_start` boot. The reviewed preloaded module
subset and headless kernel selection remain. Other component probes retain
their separate injected-script entry; service boot has no fallback to it.

## Native observations

Both passing services emit exactly one ASID-correlated record before their
service-ready marker:

```text
{knytos_beam_boot_file,"/capsule/releases/1/start.boot",{"Knytos native application","1"}}
```

The two-normal-scheduler ETS service runs under ASID 28. Its independent verifier
again checks LP1/LP0 normal-context markers, 2,000 rows, atomic total 1001000,
20 explicit GCs, three transfers and four distinct helper PIDs correlated with
native process-local cleanup. All six corrupted-capture controls reject. These
are the existing bounded ETS checks, not broader allocator/GC pressure or final
native-thread release qualification.

The one-normal-scheduler service runs under ASID 18, starts the library-only
`value_library` dependency without an application master, autoloads its module
and completes 100 client calls:

```text
library_client ready sum=10100 calls=100 checksum=343400 master=none
```

Each exact retirement receipt binds root generation 1 and principal
`0xa4497f1c63450bbf` to the corresponding ASID, with
`acknowledged=false forced=true`, before descriptor generation 2 launches the
C successor. The full campaign also passes its independent C survivor. Neither
campaign qualifies cooperative shutdown or application-stop callbacks.

## Rejection controls and earlier failures

`--boot-image-control missing` omits the boot-file image entry.
`--boot-image-control malformed` embeds the well-formed ETF integer 7 instead
of a script tuple. Both focused campaigns intentionally finish with
`outcome: failed`: the runner rejects the absent service-ready marker. Guest
terminal messages contain respectively `cannot get bo...` and `bootfile form...`
within the native diagnostic's truncated message, followed by C-runtime abort.
Neither publishes a successful boot-file observation, service readiness or a
generation-2 successor. The malformed control does not qualify arbitrary
invalid-ETF decoding. Host guards also reject the test-only option outside
service mode and service manifests without an explicit boot-file field before
creating outputs.

The evidence preserves two earlier native campaigns separately:

- The first image decoded its boot file and completed the ETS workload, but
  reached the original ten-second `boot_timeout`. The service had called
  `init:wait_until_started/0` without subscribing; that API only receives a
  notification. The corrected pending/already-started subscription retains the
  original deadline.
- The second image reached boot-file and service-ready markers, but the host
  runner's assertion expected structured-log punctuation before a raw Erlang
  display record. It stopped before replacement. The assertion now counts exact
  ASID-scoped line suffixes; missing/duplicate capture controls give counts 0/2.
  The final full campaign reuses this same VM executable with the corrected
  observer. Its build manifest therefore retains the earlier runner hash;
  `qualification-sources` separately identifies the final runner.

An initial host boot-file inspection also failed because its test expression
matched a nested argument list. The corrected expression passes all **11 host
test groups**; both outputs remain in evidence. None of these observations
closes the earlier startup-rollback signal-queue incident.

## Reproduction and identities

Use the immutable qualified export pinned to OTP
`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. Compile the existing
[`ets_service`](../../../ports/erts/tests/ets_service.erl) with
`-DKNYTOS_ERTS_NATIVE` and its application resource, then run:

```sh
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --normal-schedulers 2 --boot-timeout-ms 10000 \
  --application-dir /path/to/ets/ebin --output /tmp/erts-image-boot-build
python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-image-boot-build/beam-boot.elf \
  --erts-service-record 'ets_service ready schedulers=2 rows=2000 total=1001000 gc=20 transfers=3 exits=4' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --output /tmp/erts-image-boot-run
python3 ports/erts/tests/check-ets-service.py /tmp/erts-image-boot-run/result.json \
  --build-manifest /tmp/erts-image-boot-build/result.json
```

For the focused default profile, omit the scheduler option and package the
[`library-client`](../../../ports/erts/examples/library-client/src/) with
[`value-library`](../../../ports/erts/examples/value-library/src/) supplied by
`--dependency-dir`. Add `--erts-boot-probe-only` to its runner and use the exact
client record above. For rejection controls add the corresponding builder
option, omit the expected client record, and inspect the intentionally failed
campaign and native diagnostics. Each output directory must be new.

| Unsigned artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Earlier two-scheduler subscription failure | 4,091,424 | `8e310add3144fd36c0a42414fddfc3c63ef115802cf3397a2cf083be752ccf39` |
| Final two-scheduler ETS service | 4,091,424 | `96059440633ee8878a327fcf200cda090259d979b4ff2f4760c60c8e144956d7` |
| Final one-scheduler library client | 4,087,032 | `633b41eb6f2c8d62c4fe5146679c5801f2be9bbea0a5497d3cf828f866a36f74` |
| Malformed boot control | 4,087,032 | `ce9aad16a0d67cc608f9b7bdcc1230423664e7f250192fb8e8acfc202313e6d6` |
| Missing boot control | 4,087,032 | `3d5f7be4961aa279ede3277a4a1eaa929c4fbf4a6ff3e9177923209bf6a38d08` |

The [evidence directory](../../plans/evidence/erts-image-boot/) retains complete
build manifests/commands, input compilation ledgers, generated/embedded boot
bytes, campaign results, checker/host results and lossless serial JSON line
arrays with original and normalized identities. Source coverage resolves
1,448 repository input references, including retained earlier service/observer
sources. Upstream inputs and binaries remain identified by pinned source/object
hashes and the qualified-export ledger. The SHA-256 ledger covers every retained
evidence file except itself.

Native campaigns use QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, a 64-MiB
development disk, `time=call` and the trusted `erts_kernel.rs` policy. The
eight-participant capacity, signed eight-thread/64-stack-page limits, 16-MiB
heap and 4-MiB artifact ceiling are unchanged. No Rust, C-runtime ABI or resource
policy changed. Python compilation, source/hash and whitespace checks pass;
OTP/Picolibc checkouts are clean. The 284-page manual was rebuilt and the affected
pages visually reviewed.

Full release boot, sustained SMP/allocator/timer pressure, broader failure
cleanup and orderly native VM shutdown remain open. Hardware-derived node and
initial VM sizing remains a documented optional follow-up; this checkpoint adds
neither live VM resizing nor additional scheduler capacity.
