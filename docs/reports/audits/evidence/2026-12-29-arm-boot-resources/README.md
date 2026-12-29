# Arm boot-resource evidence

`qualified` and `minimal` preserve separate successful native runs. The
`compile-failure` directory retains earlier failed preflights; intermediate source
snapshots are unavailable. `trace-clippy-failure.log` is a separate open optional
profile diagnostic, not a native runtime failure or a passing normal check.

Final source hashes, commands and scope are in `validation.json`. Raw capture bytes
and original paths are retained. The final source belongs to the enclosing commit.
Native negative firmware/frequency/wake injection, SBSA and physical execution
are not qualified. Kernel binaries, disk images and signing keys are not included;
runner artifact inventories retain their identities without claiming they are here.
