# Native BEAM system processes and on-load callbacks — 2026-12-06

Packaged native services now start the upstream OTP system-process cohort before
the schedulers execute. A nonempty `on_load` workload passes on both supported
normal-scheduler profiles: successful loading publishes executable exports;
rejected loading completes through the real code purger without publishing the
module. The full two-scheduler campaign passes **12 fixtures and three
controls**; the default one-scheduler focused campaign passes its fixture and
signature control. Both complete signed forced replacement with a C successor.
M5 remains open.

## Shared upstream startup

The service-only
[`system-processes` patch](../../../ports/erts/otp-29.1.2-system-processes.patch)
factors the existing `erl_start` system-process block into one shared function.
The block's process creation, pointer capture and reference increments remain
byte-identical after substituting its parent parameter; a source comparison
verifies that property. `erl_start` calls the same function in its original
position. The experimental entry calls its guarded wrapper after creating the
controller root and publishing `erts_initialized`, before any scheduler runs.

Four pinned upstream BEAM modules supply six managed processes:

| Role | Module | Priority |
| --- | --- | --- |
| Code purger | `erts_code_purger` | high |
| Literal collector | `erts_literal_area_collector` | high |
| Dirty-signal handler | `erts_dirty_process_signal_handler` | normal |
| Dirty-signal handler | `erts_dirty_process_signal_handler` | high |
| Dirty-signal handler | `erts_dirty_process_signal_handler` | max |
| Trace cleaner | `erts_trace_cleaner` | normal |

The upstream helper retains system-process flags, off-heap mailboxes, spawn
options and exact `Process` references. The native wrapper rejects absent
initialization, a non-startup caller or an already published cohort. It records
each role, exact managed PID and numeric priority before scheduler entry.
`native_system_processes: true` identifies the entry in the build manifest;
the runner rejects its absence and requires six distinct publication records.

These are Erlang processes sharing the existing native schedulers. They add no
native participant, stack slot, CQ or public ABI. The experimental controller
remains their parent; this is not full `erl_start`, static-NIF initialization or
an imported release boot. Their retained references and complete VM graph live
until domain retirement. Startup publication is not a native join, cooperative
stop or physical-release receipt.

## Nonempty callback workload

The ordinary signed
[`load_service`](../../../ports/erts/tests/load_service.erl) application packages
two initially unloaded modules. Its server identifies all six live system
processes by initial call, priority and off-heap mailbox setting, then performs
three sequential load attempts through `code:load_file/1`:

1. `load_ready` enters its callback and blocks on an explicit release message.
   While it is blocked, the server verifies that the module is not loaded and
   its value export is unavailable. The callback returns `ok`; the load returns
   `{module,load_ready}`, exports become available and `value/0` returns
   `{initialized,42}`. `code:ensure_loaded/1` then recognizes the loaded module.
2. `load_reject` enters the same controlled pause, then returns the atom
   `rejected`. The real code server/purger returns `{error,on_load_failure}`.
   Loaded metadata and callable exports remain absent.
3. Only after the first rejection's terminal API result and exact callback and
   loader monitors complete does a second attempt load `load_reject`. It again
   completes with the same rejection and unpublished state.

Each callback creates a private ETS table with a 16-KiB binary. The server
retains its exact callback/loader identities, observes callback death with the
expected `ok` or `rejected` reason and loader death with `normal`, then checks
that the private table disappeared. All callback handshakes, waits and attempts
consume one original five-second workload deadline. The separate service boot
watchdog remains ten seconds; neither budget was enlarged after failure.

The ready record is:

```text
load_service ready success=1 rejected=2 callbacks=3 systems=6
```

The [verifier](../../../ports/erts/tests/check-load-service.py) correlates all six
managed system PIDs with their exact native publication records and priorities.
It also correlates each callback and loader PID with exactly one native
process-local cleanup record preceding its role marker and readiness. It checks
distinct PIDs, phase ordering, the build-manifest hash and executable identity.
Six corrupted-capture controls reject missing cleanup, an incorrect system PID,
incorrect priority, duplicate cleanup role, incorrect callback correlation and
missing readiness.

Both native profiles observe system PIDs `<0.1.0>` through `<0.6.0>` and these
callback/loader pairs, under ASID 28 for two schedulers and ASID 18 for one:

```text
{on_load_cleanup,success,<0.39.0>,<0.38.0>}
{on_load_cleanup,reject1,<0.41.0>,<0.40.0>}
{on_load_cleanup,reject2,<0.43.0>,<0.42.0>}
```

These are six finite process-local cleanup observations. They grant no final
process-refcount, native-thread join or literal-backing release authority.
The service's callback-count table, loaded successful module, kernel/controller
and system-process graph remain retained until forced retirement.

## Initial failure and scan integration

The first full native campaign passed its ten preceding C fixtures, started all
six system processes and completed the successful callback. The first rejected
callback then reached the port's explicit `scan native active old code` fatal
guard. Its failed result and complete capture remain separate from the passing
repeat; no service-ready marker or successor was published.

The final service patch selects the actual upstream old-code scan and
literal-copy GC implementations in the experimental boot profile, requiring
both retained purger and collector pointers. Nonexperimental builds keep their
terminal guards. Accepted scan/copy work remains under the upstream
system-task, process-lock, GC and retained coordinator protocols; no synthetic
success, direct free or retry is substituted. The separate pending-purge-lambda
path remains guarded.

The workload qualifies rejected first-load rollback without escaping literals
or executing old-code callers. It does not qualify literal-copy pressure,
collector/GC allocation failure, forced purge of executing code, callback
exceptions, blocked-callback shutdown, NIF initialization or module replacement.
The earlier startup-rollback signal-queue incident remains unresolved; adding
dirty-signal handlers alone does not establish its cause or close it.

## Reproduction and identities

Compile the three workload modules and copy their application resource:

```sh
mkdir -p /tmp/erts-load-input/ebin
erlc +deterministic +no_debug_info +no_line_info \
  -o /tmp/erts-load-input/ebin ports/erts/tests/load_service.erl \
  ports/erts/tests/load_ready.erl ports/erts/tests/load_reject.erl
cp ports/erts/tests/load_service.app /tmp/erts-load-input/ebin/
python3 ports/erts/build-boot-probe.py \
  --platform-build /path/to/qualified-export --workload service \
  --normal-schedulers 2 --boot-timeout-ms 10000 \
  --application-dir /tmp/erts-load-input/ebin --output /tmp/erts-load-build
python3 ports/libc/run-tests.py \
  --erts-boot-probe-elf /tmp/erts-load-build/beam-boot.elf \
  --erts-service-record 'load_service ready success=1 rejected=2 callbacks=3 systems=6' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --output /tmp/erts-load-run
python3 ports/erts/tests/check-load-service.py /tmp/erts-load-run/result.json \
  --build-manifest /tmp/erts-load-build/result.json
```

Omit `--normal-schedulers 2` for the default profile and add
`--erts-boot-probe-only` for its focused campaign. New output directories are
required. The host reference runs the same workload with `+S1:1` and `+S2:2`,
one dirty CPU and one dirty I/O scheduler, using `-s load_service reference`.
Both pass. The host additionally stops the server and checks its remaining
callback-count table is gone; that is not native shutdown qualification.

| Unsigned artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Earlier guarded two-scheduler image | 4,104,360 | `6cf010b178fea2b66a7acf70d5b41f5a465e8ae2c7288028ce6385cd735e4618` |
| Final two-scheduler image | 4,108,536 | `3d75a02e6fe3cf429d8af0f3cb3b6162d293825bb1d383850fde23921f6cbfca` |
| Final one-scheduler image | 4,108,240 | `475c3410885495e1cee031408193602ac99d08476d69f61abe34efc1046cf45a` |

The [evidence directory](../../plans/evidence/erts-system-processes/) preserves
input compilation/host commands, build manifests and commands, campaign and
verifier results, and lossless serial JSON line arrays with original and
normalized identities. Source coverage resolves 1,229 repository input
references, including the earlier guarded patch. Pinned upstream inputs and
complete binaries remain identified by the manifests and qualified-export
ledger; the SHA-256 ledger covers each retained evidence file except itself.

OTP remains pinned to `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`. Native campaigns
use QEMU 11.1.3, two Cortex-A710 vCPUs, 512 MiB RAM, a 64-MiB development disk,
`time=call` and the trusted `erts_kernel.rs` policy. Participant capacity eight,
signed eight-thread/64-stack-page limits, 16-MiB heap policy and 4-MiB artifact
ceiling remain unchanged. No Rust, native ABI or resource policy changed.
Python compilation, source/hash and whitespace checks pass; OTP/Picolibc
checkouts are clean. The 284-page manual was rebuilt and affected pages were
visually reviewed.

Full release boot, broader library/failure coverage, sustained SMP/timer pressure
and orderly native VM shutdown remain open. Hardware-derived initial node/VM
sizing remains an optional follow-up, without live VM resizing or extra native
scheduler capacity in this checkpoint.
