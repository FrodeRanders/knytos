# Minimal kernel boot evidence

See the [self-contained report](../../../reports/milestones/2026-12-05-erts-kernel-boot.md)
for scope, artifact identities, diagnostics, acceptance and unresolved work.

- `kernel-pass-*`: final integrated kernel build, commands, full passing campaign
  and serial. `kernel-*.build.json` captures its ordinary C fixture builds.
- `fresh-*`: independent rebuild; ELF, probe and runtime archive match the final
  integrated artifact. `file-regression-*` reproduces the preceding file capsule.
- `allocator-component-*`: isolated updated system-allocation provider export,
  exact compile commands and initial passing campaign. The export's
  `qualification_update` identifies the replaced provider source/object/archive;
  inherited component records retain their original identities.
- `allocator-final-*`: final thirteen-fixture/three-control allocator repeat,
  serial and individual C build manifests, including the final runtime sources.
- Earlier labels retain their original build/run/serial records separately.
  `formatter-failure-run-result.json` says passed under the earlier verdict-only
  criteria; its serial shows missing logger output and a removed handler. It
  does not satisfy the final logging gate. `fixture-bound-failure` never executes
  BEAM. `ceiling-rejection` fails host compilation before guest execution.
- `layout-rejection` is an earlier ELF rejection, without a completed build
  manifest. Its source snapshots and command/diagnostic record are partial
  historical evidence, not a fully qualified build ledger.
- `initial-resource-policy.rs`, `window-resource-policy.rs` and
  `extended-256-resource-policy.rs` retain experimental policy choices. The
  final profile is the separate repository `erts_kernel.rs`; ordinary policy
  limits remain unchanged.

`capture-format.json` records original and stored byte lengths/hashes for serial
captures; the sole normalization is CRLF to LF. Build/run JSON is copied without
rewriting outcomes. `source-coverage.json` resolves every captured `inputs_sha256`
map (including nested runtime and inherited component records), plus named C
fixture source hashes, to either a current repository file or a hash-named source
snapshot. `source-coverage-missing.json` is empty. Supplemental older basename
snapshots are not a unique source index; use the coverage ledger to distinguish
files sharing names such as `lib.rs`.

`sha256.json` covers every evidence file recursively except itself. The report's
validation also checks resolved source bytes and the staged Git blobs. Binary
ELFs, complete dependency trees and temporary QEMU disks are not committed; their
identities, dependency pins, build commands and relevant diagnostics remain here.
This ledger identifies inputs and observations; it does not explain the unresolved
startup-rollback signal-queue fault or provide a physical cleanup receipt.
