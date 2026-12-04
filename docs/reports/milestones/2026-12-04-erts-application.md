# Official BEAM embedded OTP application lifecycle — 2026-12-04

Native official BEAM now runs **two application load/start/stop cycles** through
the real OTP application controller and application masters. The demo exercises
contextual environment, registered supervisor/worker identity, 100 counter
increments per cycle, ordered lifecycle callbacks, timer cancellation and
unload. The final signed two-vCPU QEMU campaign passes **12 fixtures and three
negative controls**, including the C survivor after BEAM's deliberate abort.
M5 remains in progress; full `init`/kernel boot and native VM shutdown are open.

## Explicit configuration boundary

The new `application` workload builds `application`, `application_master` and
`application_controller` from pinned OTP 29.1.2 sources, with matching pinned
`application_master.hrl` and `logger.hrl`. Original Git blobs are checked before
patching. The controller alone receives
`otp-29.1.2-application-probe.patch`; the other two sources are unmodified.
The build manifest records original blob identities, modified source SHA-256
and compiled BEAM SHA-256. Other support modules remain the pinned shipped
preloads/bootstrap modules, including newly required `proplists` blob
`d83b4611fe2d3495a8eb3254dca71ac3ed678c5d`.

The controller's `start_embedded(BootstrapSpec, Config)` entry stores an explicit
embedded config source in its own process dictionary, then enters the existing
initialization, config validation, ETS and gen_server code. This source supplies
config terms and no init command-line arguments. Ordinary `start/1` keeps its
original init/config-file path. Public application APIs, application-master
state and lifecycle/callback implementations are not replaced.

The probe passes a metadata-only `knytos_runtime` descriptor, loaded but never
started. It does not fabricate a running kernel application. The demo declares
no application dependencies and its authenticated code is already preloaded.
This is embedded application lifecycle execution, not normal release-script,
code-server or filesystem-backed `.app` discovery. Arbitrary launch-config
decoding into application configuration remains separate integration work.

## Executed application behavior

The standard `application:load/start/stop/unload` APIs exercise:

- Static environment value 10 overridden by embedded config 41. The first
  cycle finishes at **5091** after 100 increments.
- `application:set_env` changes the value to 73 while the application is
  stopped but loaded. The second cycle finishes at **5123**.
- Application and worker contextual `get_env/1` and application identity
  resolved through the actual master/group leader.
- `start/2`, `prep_stop/1`, worker `terminate/2` and `stop/1` on both cycles.
  The worker must be live during prep_stop, and registered worker/supervisor
  names must be gone during stop. The worker traps exits so its shutdown
  executes the real gen_server terminate callback.
- Exact monitor results for both workers, supervisors and masters; two
  pending 60-second timers must no longer appear as pending after exit
  (`read_timer` returns false).
- Duplicate load/start and stop-when-stopped results, application listings,
  unloaded environment removal and the controller remaining alive.
- Two notice-level application-exit reports through the real logger backend
  to the dedicated Erlang handler, with the expected application, `stopped`
  reason, temporary type and OTP domain.

Ten distinct `erts.process` records follow the actual process-local cleanup
bodies: five processes per cycle, covering worker, supervisor, application
start helper, master and stopper. These observations do not prove final
process-structure refcount or physical frame retirement. Controller/config and
logger ETS state, code and the six native participants retain domain lifetime.
The [C18 owner-family row](../../reference/cleanup-recovery.md#receipt-coverage-map)
records the bounded qualification. Arbitrary stray application-group cleanup,
invalid embedded config and permanent-application failure policy remain open.

## Validation and preserved failures

The final BEAM domain is ASID 28; the survivor is ASID 29. The capture includes:

```text
{beam_application_phase,controller_started}
{beam_application_phase,cycle_pass,41,5091}
{beam_application_phase,cycle_pass,73,5123}
{knytos_beam_application,2,100,callbacks_pass}
[erts] terminal exit code=-2 flush=0 initialized=1 message=
[log level=ERROR id=c.runtime] [c-runtime] abort
Aborting user address space 28
```

The [campaign result](../../plans/evidence/erts-application/run-result.json)
and [console capture](../../plans/evidence/erts-application/serial.txt) preserve
signed image, kernel, firmware, resource-policy and launch observations.
Acceptance requires the fixed verdict/phases, ten unique cleanup records,
structured log IDs, intentional ERTS terminal diagnostic and exact-ASID kernel
abort. The survivor subsequently exits with zero remaining C allocations.

Two earlier guest campaigns remain separate:

| Attempt | Observation | Correction |
| --- | --- | --- |
| 1 | Controller starts and loads the demo, then the probe expects an app name in a duplicate full-spec load result; OTP returns the full specification | Use the app-name form for that assertion; add explicit top-level failure diagnostics |
| 2 | First complete lifecycle passes; `set_env` fails with missing `proplists:get_value/3` | Embed the pinned upstream `proplists` module |

Adjacent `attempt1-*` and `attempt2-*` records retain each build, commands,
failed result and full console. The
[source index](../../plans/evidence/erts-application/historical-sources.json)
maps changed source snapshots to their verified historical ledger identities.
Unchanged sources remain version controlled in the repository. Neither failure
is replaced by the passing repeat or treated as completed VM teardown; both
campaigns retain their original observation deadline.

Console captures normalize CRLF to LF for Git storage. The
[capture ledger](../../plans/evidence/erts-application/capture-format.json)
records original/stored byte identities. Two
[manifest controls](../../plans/evidence/erts-application/manifest-controls.json)
reject missing embedded-config selection and an unrecognized workload
before campaign-directory creation.

| Artifact | SHA-256 |
| --- | --- |
| Final unsigned ELF, 3,349,776 bytes | `5bf246244919d940d294a26ead8e0bd3d52016a86cf4e6aa0508c660bb74d75f` |
| Compiled application probe | `d7bdc2d1df901f12134b1db61264317292144d5f5fbc7f6c72207adb1bb12e9b` |
| Rebuilt preceding restart ELF | `580de62b239308dba252c690997ac519f5c3ae474ae65498ec5c89026ebad6b2` |

The [build](../../plans/evidence/erts-application/build-result.json) and
[independent rebuild](../../plans/evidence/erts-application/rebuild-result.json)
produce identical executable bytes. Rebuilding the
[previous restart selection](../../plans/evidence/erts-application/previous-restart-result.json)
reproduces its previously executed executable. Python syntax, evidence hashes,
source-ledger identities and Git whitespace checks pass. No Rust changes are
part of this checkpoint.

The [execution guide](../../reference/erts-boot-probe.md) documents commands
and lifetime boundaries. Actual init/kernel boot, general module/file loading,
driver/socket dispatch, wider GC/NIF/process cleanup, public logger management
and persistent sinks, and coordinated VM/native-worker shutdown remain open.
