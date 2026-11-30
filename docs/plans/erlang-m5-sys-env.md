# M5 native system arguments and environment

Select `--native-sys-env` after `--native-late-startup`. Reuse the existing
launch configuration for application environments, the CRT's `envp` adapter
and the pinned common `erl_osenv.c` tree. The current
[environment contract](../reference/application-environment.md) specifies wire
format, input bounds, ownership and supported APIs.

The [qualification](../reports/milestones/2026-11-30-erts-sys-env.md) passes
174 unfiltered M5 fixtures and three controls, the complete 32-fixture worker-libc
cohort and both default/campaign kernel regression boots. The original failed
campaigns and passing repeats remain separate. This completes the byte
environment step; the platform and complete-VM gates below remain open.

## Acceptance

- Retain the complete signed environment through descriptor verification,
  bounded config publication and strict CRT decoding. Validate malformed,
  duplicate and unknown-version records without empty fallback.
- Publish C `envp`/`environ` before constructors and retain it through finalizers.
  Keep the original read-only spans distinct from the writable C copy.
- Compile whole common/native modules and the fixture under strict warnings;
  preserve nonnative common source and reject missing real providers without
  unresolved strong imports or success stubs.
- Run actual `erl_sys_args`, native lock preparation and common initialization.
  Verify unchanged argv, copied nonempty/empty launch values and readiness.
- Exercise case-sensitive keys, replacement, merge, unordered traversal,
  unset, clear, identity merge, key/value/entry/byte limits and allocation
  rejection without losing original data or accounting.
- Exercise concurrent worker reads/writes, exact joins and global clear after
  borrows end. Use the actual system allocator selected for environment nodes.
- Reject repeated/worker constructors, invalid arguments and missing late
  startup. Inject lock rejection, partial initial import and partial merge
  failure, retaining their phase-correct owners through domain abort.
- Run the unfiltered native cohort in one guest on the preselected 64 MiB
  disk and reviewed 256-slot campaign policy, including 3072 ordinary/4096
  total CQs with 6/8 MiB backing. Verify all stored payloads and
  the exact bitmap. Keep the 5000 ms clock policy and 180/60-second deadlines.

The disk selection accounts for eight new common-runtime fixtures and larger
CRT code in the preceding cohort; the previous 48 MiB inspection had only
8170 free blocks. Each retained domain also installs nine CQs. The extended
campaign scales queue count and backing bytes after the original run's
`Load(CompletionQueue(ResourceLimit))` rejection at fixture 170; see the
[qualification](../reports/milestones/2026-11-30-erts-sys-env.md). Defaults,
per-domain queue limits and the object-store extent format are unchanged.

Success uses INFO `erts.startup.environment`. Independent log capture and
sinks remain in [the logging plan](userspace-logging.md). Actual managed
participants, initialized time supervision, managed I/O and full VM/BEAM startup
remain open. The [platform step](erlang-m5-sys-init.md) separately qualifies
headless stream completion and floating-point initialization.
