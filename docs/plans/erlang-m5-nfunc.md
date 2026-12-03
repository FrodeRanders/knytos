# M5 inactive native-function wrappers

Qualify actual wrapper allocation, reuse, replacement and destruction after
[code-lifecycle metadata](erlang-m5-code-lifecycle.md). The
[contract](../reference/erts-nfunc.md) defines shared owner initialization,
native arity/active-state gates, late PSD publication retention and exclusive
empty-PSD cleanup on a real unpublished Process.

The [report](../reports/milestones/2026-12-03-erts-nfunc.md) and
[evidence](evidence/erts-nfunc/summary.json) retain the original constructor
control, complete providers, failure boundaries and guest artifact identities.
Active BIF/NIF scheduling, managed Process/GC ownership, interpreter/BEAM boot and
ordered shutdown remain open.

Continue with [generated guard dispatch and binary slicing](erlang-m5-guard-dispatch.md).
