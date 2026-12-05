# Image-loaded application evidence

The [report](../../../reports/milestones/2026-12-05-erts-release-application.md)
contains results, artifact identities, diagnostics and remaining gates.

- `missing-diagnostic-*` retains the first failed guest independently: kernel,
  stdlib, autoload and application cycles completed, then the missing-resource
  check received `undef` because `erl_posix_msg` was absent.
- `focused-*` is the passing repeat with the error-message module and a checked
  dependency rejection before stdlib starts.
- `final-*` is the full passing twelve-fixture/three-control campaign with strict
  output and cleanup acceptance. Individual C fixture manifests are retained.
- `fresh-*` reproduces the final ELF, probe and native runtime archive.
- `kernel-regression-*` reproduces the preceding kernel ELF unchanged.
- `validation.json` records two manifest rejection controls and manual command
  checks. The prerequisite export is reused, not requalified from scratch here.

Build/run JSON retains original outcomes. Serial capture normalization is only
CRLF to LF; original/stored hashes and lengths are in `capture-format.json`.
`source-coverage.json` resolves all captured `inputs_sha256` maps, including
nested C runtime records, and C fixture source hashes. Changed source snapshots
are hash-named under `sources`; current files supply unchanged identities.
`source-coverage-missing.json` is empty. `sha256.json` covers every evidence file
recursively except itself. The staged Git bytes are checked against both ledgers.
Binary executables, dependency trees and QEMU disks are identified by their
manifests and are not committed. These records grant no native join or physical
cleanup authority and do not close the earlier startup-rollback fault.
