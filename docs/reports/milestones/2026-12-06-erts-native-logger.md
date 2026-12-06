# Native OTP severity and diagnostic streams — 2026-12-06

OTP events now reach Knytos with native severity and a configurable log ID per
handler. An ordinary warning previously appeared as INFO under `erts.stdout`;
it now appears as WARN under `erts.otp`. Applications can use public OTP logger
filters and configuration APIs to select independent diagnostic namespaces
alongside an explicit aggregate. All accepted records retain the common console
flow and kernel-supplied ASID/LP/timestamp.

The final signed two-vCPU campaign passes **12 fixtures and three controls**.
An independent exact-record checker verifies **79 native records** from the
launched VM, including all eight OTP levels, four producers, filtered namespaces,
aggregate copies, live ID updates, rejected updates and removal. The finite
release regression also passes its focused campaign with the new routes.
This adds no retained capture, file sink or network publication service.

## Native boundary

The [handler](../../../ports/erts/knytos_erts_logger.erl) uses the existing checked
`knytos_log_event` C producer API. It maps emergency/alert/critical to FATAL,
error to ERROR, warning to WARN, notice/info to INFO and debug to DEBUG. The
fixed formatter retains the original OTP level in each body. FATAL is a
diagnostic severity, not a shutdown or abort request. Stdout/stderr remain
INFO `erts.stdout` / ERROR `erts.stderr` compatibility routes.

The default handler ID is `erts.otp`. Handler-specific configuration accepts
`#{log_id => <<"myapp.orders">>}` with the native 1..48-byte ASCII ID grammar:
letters/digits/dots/underscores/hyphens, beginning with a letter or digit.
Unknown options and invalid IDs reject before configuration publication;
rejected updates preserve the installed route. Unsupported formatter replacement
still rejects. Primary level, per-handler level and public OTP filters retain
their normal roles.

The [I/O adapter](../../../ports/erts/knytos_erts_io.erl) shares its existing
4096-byte request admission, complete Unicode validation, control escaping and
128-byte UTF-8 body framing with the new event route. The
[native patch](../../../ports/erts/otp-29.1.2-native-logger.patch) adds the internal
`{knytos_log,Severity,IdBinary}` selector to the experimental native
`erlang:display_string/2` backend. Severity uses existing C constants 1..6. It
copies the bounded ID into stack storage and retains input borrows through one
synchronous C call. Malformed tuple arity/severity/ID type/size, non-byte
bitstrings, invalid ID/body contents and oversized bodies reject without emission. Unaligned byte binaries
are supported. Application code uses `logger`, not this internal selector.

No syscall register ABI, capability owner, descriptor or asynchronous transport
is introduced. IDs are application diagnostics, not authenticated identity or
file paths. Native acceptance confirms synchronous log copying, not delivery or
durability. Failure after a previously emitted prefix gives no replay authority.
The existing runtime-lifetime VM graph and forced-retirement policy remain.

The builder captures the new patch and records `native_logger_routing` for the
integrated kernel/release/service profiles. The runner requires that selection
and updates its finite kernel/release expectations to the native OTP routes.
No legacy routing fallback is generated or accepted by those current profiles.

## Execution and exact checks

The [qualification application](../../../ports/erts/tests/native_logger_service.erl)
is compiled and packaged through the normal service builder. Four concurrent
Erlang producers emit emergency through debug once each. Odd producers use an
audit domain and even producers a worker domain. The actual logger server
routes every event to an explicit aggregate ID `erts.otp` and one of
`demo.audit` / `demo.worker`: 32 events produce 64 exact records.

The audit handler changes to `demo.audit.v2`; an INFO notice reaches it and the
aggregate. An invalid ID, unknown option and unsupported formatter replacement
reject, after which a WARN event still reaches the installed route and aggregate.
Both filtered handlers are removed. A final ERROR event reaches only the
aggregate. These five additional records bring the OTP total to 69.

Ten other records cover 1-byte and 48-byte IDs, TRACE/FATAL diagnostics, an
unaligned binary ID, a direct empty body, escaped controls, two Unicode frames,
stdout, stderr and the application ready record. The empty helper write emits
nothing. Invalid selectors, levels, IDs, non-byte binaries, UTF-8, control bytes,
oversized bodies/requests and unsupported ID types all reject. Exact comparison
finds no emitted rejection sentinel or extra record.

The [checker](../../../ports/erts/tests/check-native-logger.py) verifies the
complete severity/ID/body multiset only for the launched ASID, including each
body's 128-byte bound. Its four unsafe controls alter severity, ID, record
presence and duplication; all reject. This checks native record fields rather
than relying on the Erlang ready marker or message prefixes alone.

Readiness is followed by signed zero-grace replacement. The exact kernel
receipt for ASID 28, root generation 1 and principal `0xa4497f1c63450bbf` records
`acknowledged=false forced=true` before the C successor launches under descriptor
generation 2. That successor and the following independent C survivor succeed.
This is finite idle-domain forced retirement, not orderly VM shutdown or native
joins. The six-participant cohort and one normal scheduler remain unchanged.

## Preceding filter failure

The first native campaign's runner passed its startup/replacement controls, but
the independent routing checker **failed**: all 35 expected aggregate OTP copies
were absent. The filtered records and ten other records were present. The
captured resource used OTP's default handler without replacing its domain
filters; pinned OTP's default handler filters custom domains.

The qualification now explicitly sets the aggregate's `filters` to `[]` and
`filter_default` to `log`. It preserves the domain filters of the two independent
handlers. The native handler and C routing implementation did not change for
this correction. The manual makes the aggregate choice explicit. The initial
runner result, failed checker output, build/input records, exact earlier test
source and serial remain separate from the final passing campaign. The earlier
runner pass is not classified as a passing routing qualification.

## Artifacts and reproduction

OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. The final
campaign uses QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, the preselected
64 MiB disk and trusted `erts_kernel.rs` resource policy. Deployment retains
eight admitted threads, 64 stack pages per thread and `time=call`. The signed
artifact ceiling is unchanged.

| Artifact | SHA-256 |
| --- | --- |
| Final service unsigned ELF, 4,091,128 bytes | `ad940f2aa2bbca267da87a3037639b821684ffe27c0d50f895c9024bebe2bc20` |
| Initial nonqualified service ELF | `862833aa2f05d95a41dae47451c95d484b03664435142afc091040a6de682523` |
| Finite release regression ELF | `7fe161aebc7ad3a99a0b60f95deeba0c1f0067cc2729d809007e139516778c94` |

The [evidence directory](../../plans/evidence/erts-native-logger/) retains build
commands/manifests, compiled application provenance, runner results, serial,
exact checker results/controls and source/hash coverage. Serial text is
normalized only from CRLF to LF and stored as a JSON array of lines with
terminators, preserving the empty record's final space. Original, decoded and
stored hashes/lengths are recorded. Executables,
dependency trees and disk images are identified but not committed. All captured
repository source references resolve to the current source or retained earlier
bytes. OTP and Picolibc dependency checkouts remain clean.

After compiling `native_logger_service.erl` and copying its resource into one
`ebin` directory, reproduce with fresh output directories:

```sh
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --application-dir /path/to/ebin --output /tmp/erts-native-logger-build
python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-native-logger-build/beam-boot.elf \
  --erts-service-record 'native_logger ready records=69 producers=4' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --output /tmp/erts-native-logger-run
python3 ports/erts/tests/check-native-logger.py \
  /tmp/erts-native-logger-run/result.json
```

The finite `release` regression passes one fixture and signature-tamper
rejection: two application cycles, 200 calls, seven exact log records, logger
proxy delivery and 21 distinct process-local cleanups. It uses the same native
ERTS archive as the final service. A manifest control with
`native_logger_routing=false` rejects before campaign output creation. Python
compilation and diff whitespace checks pass. No Rust source changed. The manual
was rebuilt and changed pages visually reviewed.

Retained log capture/subscriptions, files, authenticated network publication,
per-Erlang-PID routing, sustained log pressure and handler/output failure
recovery remain open. The earlier startup-rollback signal-queue fault also
remains unresolved. This producer increment does not close general OTP library,
GC or coordinated native-shutdown gates.
