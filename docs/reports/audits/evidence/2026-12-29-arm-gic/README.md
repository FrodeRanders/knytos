# Arm GIC checkpoint evidence

`qualified` and `minimal` contain successful native runs. `compile-failure`,
`socket-failure` and `unsupported-negative` preserve separate failed setup attempts.
The latter did not execute a guest. Host negative cases exercise the production
parser/resolver; they do not prove native malformed-firmware execution.

Manifests identify boot inputs, kernels, bundles and QEMU arguments. Final source
hashes and commands are in `validation.json`; intermediate source snapshots are
unavailable. Kernel binaries, disk images, signing keys and private TPM state
are not included. Raw log bytes and original path identities are preserved.
Artifact inventories from the runner may name unarchived kernel/symbol binaries;
their hashes identify those captures, not a claim that those binaries are here.

The final source lives in the enclosing commit. SBSA and physical execution,
general firmware backing/readers and native negative execution remain open.
