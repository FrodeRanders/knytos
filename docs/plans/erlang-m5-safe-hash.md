# M5 native I/O registry hash prerequisite

Qualify the real common `safe_hash.c` and `safe_hash.h` on the native allocator
and mutex backend. Select `--native-safe-hash` after `--native-errno`. This
supplies the non-contiguous event registry primitive needed by common check-I/O;
it does not implement descriptor polling, driver dispatch or I/O startup.

## Acceptance

- Preserve nonnative common source and use the whole real module. Native
  initialization requires startup identity and the real ready allocator prefix,
  zeroed caller-owned storage and one terminal attempt. Validate the actual
  driver-event allocation type, callbacks, bounded retained name and initial
  size before mutation. Initial sizes are 16..1024, rounded by common code.
- Keep the native bucket-vector limit at 1024 slots before signed growth
  arithmetic or next-vector allocation. A rejected growth retains the accepted
  insertion, original entries/vector, all locks and acquired rehash fence through
  bounded reporting and domain abort. It grants no rollback or replay.
- Exercise 16 real mutexes and actual common insertion, duplicate lookup,
  concurrent rehash, statistics, quiescent enumeration and erase. Two workers
  insert distinct and shared keys; returned entry pointers remain borrowed
  through exact joins. Erase only after those borrows end. Selected callbacks
  allocate/free plain typed entry bytes; this does not qualify arbitrary
  resource-bearing driver callbacks or concurrent erase behind a lookup.
- Reject repeated and worker initialization, undersized initialization, a
  fourth-mutex constructor submission failure and growth beyond the selected
  vector bound. Preserve the phase-correct complete prefix without finalizers,
  failing-stack cleanup or release of prepared mutexes.
- Keep the containing table/vector/lock graph for runtime lifetime. After exact
  joins and entry erasure, normal C exit disposes retained plain backing. No
  table-stop API, mutex destruction, TSD retirement or physical-release proof
  is added.
- Retain an unwrapped consumer, expected provider-omission controls, no strong
  undefined imports, strict common GNU23 / `-Wall -Werror` and actual fixture
  C11 / `-Wextra -Werror`. Preserve existing full-cohort cases and deadlines.
- Validate the C structured logging front end through ordinary C startup and
  native startup/workers: bounded ID, severity, borrowed UTF-8 body, invalid
  inputs with unchanged output, marked truncation and zero logging allocation.
  Metadata remains application-selected console text, not trusted source identity.
- The expanded cohort has 133 distinct desired deployments. Use the explicit
  [256-slot campaign profile](../../crates/catten/src/resource_policy/deployment_campaign_256.rs),
  verified to inherit every other default. Keep the previous 128-slot profile,
  default 64-slot policy, 32 MiB selected disk, five-second clock policy and
  original observation deadlines. Inspect all persisted payloads and bitmap.

The [qualification](../reports/milestones/2026-11-29-erts-safe-hash.md) passes
133 signed fixtures and three controls, eight provider omissions and strict
whole-source/fixture compilation. All 14 C ABI and 73 runtime host tests pass;
three policy tests verify the explicit 256-slot profile. Inspection verifies
all 160 payloads and the exact bitmap, with 1746 free blocks on the selected
32 MiB disk. Full check-I/O remains open.

Next I/O integration requires an owning native pollset, generation-qualified
source registration and notification tied to actual accepted operations. A CQ
hint is not descriptor readiness. Source owners must retain pending operations,
memory borrows and original charges until confirmed completion/cancellation;
removing an event token cannot release an uncertain loan. The existing native
poll-interrupt owner remains distinct from this registry. Full check-I/O still
rejects until those boundaries and driver callback lifetimes are implemented.
