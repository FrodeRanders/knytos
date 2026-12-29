# ACPI catalog checkpoint evidence

Six boot/shutdown profiles retain original runner logs, serial captures and
input/artifact manifests. Shutdown deliberately exits via PSCI; its generic
`guest-exited` result is interpreted with the runner's verified shutdown result.
Twelve public TPM handoff cases retain their separate serial/TPM/QEMU captures,
package/firmware/container identities and complete source hashes.

Initial host and strict-Clippy preflight failures are separate from passing
repeats. Intermediate source snapshots are unavailable. Final source belongs to
the enclosing commit; the handoff source hashes match it. Kernel/disk binaries,
private keys and TPM state are omitted. Raw original path identities in captures
are historical metadata, not dependencies on those temporary paths. See the
parent report and validation.json for scope and qualification limits.
