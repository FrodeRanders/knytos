# Packaged native BEAM service evidence

The [report](../../../reports/milestones/2026-12-05-erts-service-package.md)
contains results, artifact identities, diagnostics and remaining gates.

- `initial-*` is the first passing focused service/replacement campaign.
- `earlier-full-*` and `earlier-watchdog-*` retain the passing/rejecting checkpoints
  before the absolute-deadline readiness refinement.
- `final-*` is the full passing twelve-fixture/three-control campaign, with
  an additional signed C successor after exact forced retirement.
- `watchdog-*` preserves a deliberate one-ms boot rejection. Its runner result
  remains failed because no ready marker appeared. `watchdog-control.json`
  records that expected disposition independently of passing campaigns.
- `fresh-*` reproduces service ELF, root BEAM and C runtime archive.
- `release-regression-*` reproduces the preceding finite release ELF unchanged.
- `example-build.json` identifies example source/compile inputs and the exact
  supplied BEAM/resource hashes. `host-tests.txt` and `cli-controls.json` retain
  the focused host checks. Individual C fixture/successor build manifests remain.

Build/run JSON retains original outcomes. Serial capture normalization is only
CRLF to LF; original/stored hashes and lengths are in `capture-format.json`.
`source-coverage.json` resolves all captured repository `inputs_sha256` maps,
including C runtime/fixture and example source identities, to current files or
hash-named snapshots. The missing-source list is empty. Precompiled application
input identities remain in the package manifest; the matching example sources
and compiler invocation permit reconstruction. Executables, complete dependency
trees and temporary disks are identified rather than committed.

`sha256.json` covers every evidence file recursively except itself. The staged
Git bytes are checked against both ledgers. Forced retirement is the kernel's
exact-root disposition; these records grant no cooperative ERTS stop, native join
or active-I/O cleanup proof and do not close the earlier startup-rollback fault.
