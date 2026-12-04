# Official BEAM actual init and embedded boot script — 2026-12-04

Native BEAM now executes the actual upstream OTP `init` process with an
authenticated embedded script. Init parses arguments, creates its boot worker
and on-load handler, evaluates the script, starts the unmodified application
controller through its `kernelProcess` handshake, and reaches
**`{started,started}` after normal boot-worker exit**. The supervised demo then
runs 100 increments and completes ordinary application shutdown/unload.

The final signed two-vCPU QEMU campaign passes **12 fixtures and three negative
controls**, including a C survivor after BEAM's deliberate abort. M5 remains
in progress: this is minimal native init-script execution, not full
`erl_start`, kernel/stdlib application boot or orderly native VM shutdown.

## Native input seam and original OTP execution

The `init` selection compiles `init`, `application`, `application_master` and
`application_controller` from pinned OTP 29.1.2 sources with matching headers.
The init source Git blob is `d09a1ed23bf1da13c76180230ef357d0a14e90ba`.
Only init receives `otp-29.1.2-init-probe.patch`; the three application modules
are unmodified. In particular, the prior application-controller config patch
is not applied. The controller source SHA-256 is
`1e35868c4c2898305eaf9de240f14ceed0b225ac55feb937573b27adbf3b18d6`,
matching the pinned upstream source byte-for-byte. The build manifest retains
original blobs, modified source identities and compiled-module hashes.

`boot_embedded(BootArgs, Script, Observer)` retains the supplied script and
observer, then calls upstream `boot/1`. It adds a registration notification
and selects an embedded acquisition path for the normal boot worker. That
path supplies the real script evaluator's state directly, without starting
the file loader or reading a boot file. Embedded and ordinary file preparation
join the same extracted `finish_boot` tail. Ordinary `boot/1` retains its file
path; actual argument parsing, on-load process, boot loop, script interpreter,
kernel-process acknowledgement and startup subscription remain upstream code.

Script and argument terms are inside the signed probe module. No external
unauthenticated script or filesystem search path is introduced. This is not
yet a general launch-config decoder. The script uses `preLoaded`,
`kernelProcess`, `apply` and `progress` instructions. Its controller starts
through ordinary `application_controller:start/1`, whose config/argument
requests now reach the actual init process.

The bootstrap application descriptor remains metadata-only `knytos_runtime`,
loaded but never started. It does not impersonate a running kernel application.
The demo declares no application dependencies; its code is preloaded. The
native C entry still composes the existing constructor chain and creates a
probe process before that observer starts init. Full `erl_start` remains open.

## Checked behavior and lifetime

The probe checks registration as `init`, user argument `init-script`, plain
argument `plain-probe`, script identity and `{starting,starting}` status while
the real boot worker waits at the probe's apply-command handshake. It installs
a monitor before releasing that worker, consumes the real startup subscription,
observes normal worker exit, and requires completed `{started,started}` status.
A second startup subscription must return `started` immediately.

The controller PID must appear in init's actual links, proving the
`kernelProcess` link/acknowledgement path. The actual empty on-load handler is
run through `init:run_on_load_handlers/0` and exits through its monitor protocol;
no nonempty user on-load callback is qualified.

The script loads and starts the demo through standard application APIs, using
runtime environment value 41. The counter reaches 5091 after 100 increments.
Application identity, prep_stop, worker terminate, application stop, master/
supervisor/worker monitors, timer cancellation, a notice-level controller
exit report through the dedicated logger handler, and unload all pass.

Seven distinct `erts.process` records follow actual local cleanup: the boot
worker, empty on-load handler, and five application processes. Init, controller,
logger table, script/code state and the six native participants retain domain
lifetime. Neither startup notification nor boot-worker death grants native
stack/frame release authority. The [C18 owner-family row](../../reference/cleanup-recovery.md#receipt-coverage-map)
records this bounded extension; native worker joins and VM teardown remain open.

## Campaign and reproducibility

The final BEAM domain is ASID 28 and prints:

```text
{beam_init_phase,script_started}
{beam_init_phase,application_stop_pass}
{knytos_beam_init,init_script,5091,boot_pass}
[erts] terminal exit code=-2 flush=0 initialized=1 message=
[log level=ERROR id=c.runtime] [c-runtime] abort
Aborting user address space 28
```

The [final result](../../plans/evidence/erts-init-script/run-result.json) and
[console capture](../../plans/evidence/erts-init-script/serial.txt) retain exact
signed-image, kernel, firmware, resource-policy and launch observations.
The survivor launches as ASID 29 and exits with zero remaining C allocations.
Acceptance includes the fixed Erlang verdict/phases, seven unique cleanup
records, structured log IDs, intentional ERTS terminal diagnostic and exact-ASID
kernel abort. No guest campaign fails in this batch.

The initial focused pass uses the same executable before the host checker adds
explicit cleanup-count/result fields. Its separate `initial-*` build, commands,
result and console remain in the evidence directory. The exact initial checker
is preserved as `initial-run-tests.py`; other inputs match the current sources.
Console captures normalize CRLF to LF for Git storage, with original/stored
identities in the [capture ledger](../../plans/evidence/erts-init-script/capture-format.json).

| Artifact | SHA-256 |
| --- | --- |
| Final unsigned ELF, 3,382,664 bytes | `3dd7c1efc6f27e3262aa920d2c0e2e06893a1d451cb85c67d2de26bbfd49b74e` |
| Compiled init probe | `df77880409b7ce6c26d84e15bbebd6b6baacfdfa9950fcd1d76344bd8fdd61f0` |
| Rebuilt prior application ELF | `5bf246244919d940d294a26ead8e0bd3d52016a86cf4e6aa0508c660bb74d75f` |

Two fresh init builds produce identical executable bytes; see the
[build](../../plans/evidence/erts-init-script/build-result.json) and
[reconstruction](../../plans/evidence/erts-init-script/rebuild-result.json).
The [preceding application selection](../../plans/evidence/erts-init-script/previous-application-result.json)
reproduces its previously executed executable. Adjacent command records retain
the source/compiler/link inputs. Two [manifest controls](../../plans/evidence/erts-init-script/manifest-controls.json)
reject a missing embedded-script flag or conflicting controller override before
campaign-directory creation. Python syntax, evidence hashes, source-ledger
identities and Git whitespace checks pass. No Rust changes are included.

The [execution guide](../../reference/erts-boot-probe.md) documents commands
and current boundaries. Full kernel/stdlib application startup, real loader/
code-server/user I/O integration, other boot options, nonempty on-load work,
general process/NIF/GC failure cleanup, init stop/restart and coordinated
native VM shutdown remain open.
