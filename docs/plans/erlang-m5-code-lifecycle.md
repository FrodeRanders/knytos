# M5 code-lifecycle metadata

Qualify actual upstream code/literal metadata construction after
[bounded literal scans](erlang-m5-literal-scan.md). The
[contract](../reference/erts-code-lifecycle.md) defines once-only startup,
exactly two metadata export publications, immutable constructor state, atomic
request-limit access and complete prefix retention through terminal rejection.

The [qualification report](../reports/milestones/2026-12-03-erts-code-lifecycle.md)
and [evidence](evidence/erts-code-lifecycle/summary.json) retain source identities,
provider controls, guest runs and signed artifacts. Managed code publication,
purger/collector/GC ownership, interpreter/BEAM boot and ordered shutdown remain
open; metadata construction supplies none of their completion proofs.
