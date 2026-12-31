# Rust toolchain selection

Knytos has two exact compiler pins. A compiler's channel is selected for the
build being performed, not for the entire source package or its runtime ABI.
Shared protocol/launch sources are still compiled with nightly when included in
the kernel or freestanding runtime graph.

| Work | Pin and selection |
| --- | --- |
| Host signer, fixture generators and host advisory tooling | Rust **1.101.0**, declared in [`tools/cluster-sign/rust-toolchain.toml`](../../tools/cluster-sign/rust-toolchain.toml). Host wrappers select it explicitly, even when called from the OS checkout. |
| Qualified complete host suites | The packages in [`.cargo/stable-host-packages`](../../.cargo/stable-host-packages), plus the `knytos-lifecycle` library-only suite, use 1.101.0 through [`run-stable-host-checks.sh`](../../scripts/run-stable-host-checks.sh). |
| Kernel, EL0 runtime/services, allocator-backed shared ownership and UEFI images | [`rust-toolchain.toml`](../../rust-toolchain.toml) retains **nightly-2026-11-14**. |
| Kernel allocation/retirement harnesses and other unqualified host packages | The root nightly pin; unknown packages never silently enter the stable set. |
| Repository formatting | Root nightly rustfmt and the existing workspace formatting policy. |
| Exported SDK | Schema 3 records `toolchain` for target builds and `host_toolchain` for logic tests/signing, with both selections bound by the reviewed SDK fingerprint. |

Install both selections:

```sh
rustup toolchain install 1.101.0 --profile minimal --component clippy
rustup toolchain install nightly-2026-11-14 --component rust-src --component llvm-tools
scripts/run-stable-host-checks.sh test
scripts/run-stable-host-checks.sh clippy
scripts/run-host-tests.sh
cargo fmt --all -- --check
```

The stable runner enters a temporary directory to avoid the kernel's Cargo
configuration, chooses matching Cargo/rustc/rustdoc and Clippy toolchain, clears
`RUSTC_BOOTSTRAP`, and writes to `target/host-stable`. Host wrappers retain their
explicit pinned build before executing a signer; a failed build cannot select a
previous executable. The combined host runner runs the qualified suites on
stable and the remaining packages/harnesses on nightly. The lifecycle library
also runs on stable; its separate charged-allocation integration harness remains
nightly. The embedded TLS library keeps its deliberately disabled upstream tests;
its stable lint check compiles the library without forcing that harness on.

## Why the remaining builds use nightly

Rust 1.101.0 is a stable release. Basic custom allocator support for `Vec` and
`Box` is available, but our `AllocatorNightly`/allocator-backed `Arc` usage still
needs `allocator_ext`. Those allocations preserve original sponsorship and
deallocation/refund ordering. Moving to stable must preserve those contracts.
`Step`, `advance_by` and `extend_one` also remain unstable in this release.
The custom JSON target and `build-std` paths require nightly Cargo. Kernel and
runtime dependency features, custom target/code-generation contracts and UEFI
artifact qualification remain a later migration scope.

Do not use `RUSTC_BOOTSTRAP`, remove resource charging, or substitute a target
with different ABI/FP/stack behavior to claim stable support. Compiler checking
alone does not qualify native execution or complete retirement.

## Updating the pins

Update the signer pin, qualified host checks, CI host installations and SDK
metadata together. CI input controls distinguish host and target installation
steps and reject drift against their respective pins. Source-capture runners
include the host selection with their versioned inputs. Preserve historical
captures with their original compiler identities.

Stable host migration does not qualify a new kernel compiler. A future target
compiler change must retain signed executable/runtime ABI selection, assembly
section checks, resource ownership, TLS backend policy and both architectures'
required native campaigns. See [execution targets](execution-targets.md),
[metadata admission](metadata-admission.md) and
[repository dependencies](../guides/repository-dependencies.md).
