# M5 native platform and floating-point initialization

Select `--native-sys-init` after `--native-sys-env`. Complete the next native
`early_init` platform hook with the real locked fixed stream and an AArch64
IEEE floating-point setup. Stage the pinned `sys/unix/sys_float.c` as native
`sys_float.c`, changing only its platform initializer; preserve its actual
conversion helpers and the nonnative branch.

The [qualification](../reports/milestones/2026-11-30-erts-sys-init.md) passes the
fresh unfiltered 181-fixture campaign and three controls. All 208 stored payloads
and the exact bitmap verify. The earlier prototype remains separate. This
completes the component platform hook; the complete-runtime gates below remain
open.

## Acceptance

- Compile complete native/common modules and the fixture under strict warnings.
  Retain actual generated Make selection and real providers; reject omitted
  platform/float providers without accepting unresolved strong imports.
- Require startup identity, completed system arguments/environment and a fresh
  phase before mutation. Publish readiness after stream setup and verified
  FPCR/FPSR initialization. Retain the containing graph on failure, without
  finalizers or constructor replay.
- Exercise actual Picolibc setvbuf, fixed console output and upstream numeric
  conversion helpers with caller-owned strings/buffers. Distinguish conversion
  checks from Erlang BIF/term integration.
- Verify fresh worker defaults and separate FPCR/FPSR state across two workers,
  real event waits, syscalls and exact joins. Retain all event/payload borrows
  through their final producer return and join. This is not managed scheduler
  registration or a physical-retirement proof.
- Reject repeated, worker, missing-prerequisite and out-of-phase float calls.
  Inject stream and float-hook rejection, retaining original heap bytes, startup
  graph and unchanged FP state at those unstarted preparation boundaries.
- Run all 181 M5 fixtures and three controls in one guest using the existing
  explicit 64 MiB disk and reviewed 256-slot/3072-ordinary-CQ campaign policy.
  Keep clock sample age 5000 ms, boot deadline 180 seconds and case deadline
  60 seconds; verify the persisted payload hashes and exact bitmap.

Success uses INFO `erts.startup.platform`. Independent capture and file/network
sinks remain in [the logging plan](userspace-logging.md). The [fixed native early-startup integration](erlang-m5-early-init.md) qualifies
these hooks in one constructor path. Actual managed participants, initialized
time supervision, managed I/O, whole emulator link/boot and first BEAM execution
remain open.
