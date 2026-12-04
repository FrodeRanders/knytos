# M5 environment terms and native OS BIF policy

Continue after [generated guard dispatch](erlang-m5-guard-dispatch.md) with the
complete actual OS BIF, environment and byte-conversion providers. The
[contract](../reference/erts-env-bifs.md) defines bounded native term conversion,
independent result ownership, tree locking, normal preparation rejection and
terminal partial-result retention.

The [report](../reports/milestones/2026-12-04-erts-env-bifs.md) and
[evidence](evidence/erts-env-bifs/summary.json) retain complete providers,
omission controls, signed environment fixtures, worker handoff, the remaining
interpreter dependencies and artifact identities. Unix process identifiers,
port environments, managed execution, official interpreter/BEAM boot and ordered
OTP shutdown remain open. Unix signals are unsupported by the native profile.

Continue with [native math BIFs](erlang-m5-math-bifs.md).
