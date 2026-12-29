# Static firmware checkpoint evidence

Six native cases retain separate runner, serial and artifact/input manifests.
The shutdown case intentionally exits via PSCI: its generic diagnostic says
`guest-exited`, while the runner separately requires test completion and verified
poweroff. Other cases complete their selected regression/minimal boundary.

`compile-failure.log` preserves a separate initial preflight; intermediate source
snapshots are unavailable. The register-model unsafe packing control is expected
to reject, not an unexplained campaign failure. Final source identities, removed
legacy-source identities and commands are in `validation.json`.

Raw capture bytes and original path identities are retained. The final source
belongs to the enclosing commit. Kernel binaries, disk images and signing keys
are omitted; original runner artifact inventories identify those inputs without
claiming the binaries are archived here. No native malformed-firmware or physical
platform qualification is implied by host negatives or baseline MSI tests.
