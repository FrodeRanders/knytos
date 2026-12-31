# Namespace observation evidence

See the [checkpoint](../../2026-12-30-aml-namespace.md) and current
[host contract](../../../../../tools/aml-probe/README.md#same-worker-namespace-observations).

- `qualified/results.json` records the final 23 synthetic cases, three captured
  firmware checks and four controls. Runtime-source, archive and binary identities
  and compiler versions are inline. ASL/AML files and stdout/diagnostics accompany
  the results. `firmware-*` retains the exact copied tables and capture identities,
  with manifests/DSDT names usable directly as offline capture replay bundles.
- `controls/` retains mutated adapter headers; `validation.json` identifies the
  compiled control binaries. Bypassed status/identity/absolute-depth checks accept
  bad graphs. The ordinary-lookup control rejects valid upward search. These are
  control observations, not qualified routes.
- `rust-parsers.txt` records 36 production-parser tests and four unsafe controls
  consuming the eight accepted namespace snapshots with actual copied context.
- `regression/` retains the ordinary 42-case sanitized AML campaign and six
  controls. Its recorded documentation hashes precede the documentation update;
  compiled C/header, patch, pin and launcher identities are unchanged.
- `tooling.txt` records four existing host source/snapshot/worker tests.
- `preflight-1/`, `preflight-2/` and matching top-level text retain the two failed
  iasl preflights. They are separate from successful worker qualification.
- `passing-initial/`, `passing-initial-controls/` and `rust-parsers-initial.txt`
  preserve the earlier passing 21-case/35-parser-test checkpoint before adding
  the absolute-depth/cache qualification. They are not substituted for final runs.

Log files use `.txt` here so ordinary Git addition includes them. Original command
paths remain historical metadata; use the archived table/source bytes when
reproducing. `SHA256SUMS` identifies every evidence file except itself. The
`validation.json` source hashes bind the Rust parser sources and final runtime
inputs to this working-tree checkpoint; no commit is claimed for uncommitted code.

Reproduce the final scope from the repository with the local pinned uACPI object:

```sh
capture_evidence=docs/reports/audits/evidence/2026-12-30-aml-namespace/qualified
python3 -B scripts/run-aml-namespace-test.py \
  --capture "$capture_evidence/firmware-0" \
  --capture "$capture_evidence/firmware-1" \
  --capture "$capture_evidence/firmware-2" \
  --output target/aml-namespace-repeat
python3 -B scripts/tests/test-acpi-routing.py \
  --namespace target/aml-namespace-repeat/results.json
```

Captures are the previously qualified native table sets named in the report;
the new campaign itself is host-only. A single table can also be inspected with
`scripts/run-aml-probe.py --dsdt TABLE --method '\_SB.PCI0._PRT' --namespace`
and a fresh `--output` directory. This evidence establishes no native interpreter,
hardware cancellation, platform resource admission or production custody gate.
