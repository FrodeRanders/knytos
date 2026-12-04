# M5 native math BIFs and finite-result error policy

Continue after [environment BIFs](erlang-m5-env-bifs.md) with the complete real
math provider. The [contract](../reference/erts-math-bifs.md) defines all 24
entry points, numeric vectors, native errno policy, late error ownership,
worker FP/errno isolation and exact cleanup.

The [report](../reports/milestones/2026-12-04-erts-math-bifs.md) and
[evidence](evidence/erts-math-bifs/summary.json) retain the original-provider
control, complete-source provenance, real SDK backend definitions, provider
omission controls, guest identities and remaining interpreter dependencies.
Managed execution, the remaining registry handlers, official interpreter/BEAM
boot and ordered OTP shutdown remain open.
