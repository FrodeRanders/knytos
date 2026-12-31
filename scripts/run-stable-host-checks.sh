#!/usr/bin/env bash
# Host-only suites. Never inherit the kernel's freestanding Cargo configuration.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHANNEL="$(sed -n 's/^channel = "\([^"]*\)"/\1/p' "$ROOT/tools/cluster-sign/rust-toolchain.toml")"
MODE="${1:-test}"
case "$MODE" in test|check|clippy) ;; *) echo "usage: $0 [test|check|clippy]" >&2; exit 2 ;; esac
export CARGO_BUILD_RUSTFLAGS="${CARGO_BUILD_RUSTFLAGS:--D warnings}"
CARGO="$(rustup which --toolchain "$CHANNEL" cargo)"
export RUSTC="$(rustup which --toolchain "$CHANNEL" rustc)"
export RUSTDOC="$(rustup which --toolchain "$CHANNEL" rustdoc)"
# clippy-driver and Cargo subprocesses must select this pin too.
export RUSTUP_TOOLCHAIN="$CHANNEL"
unset RUSTC_BOOTSTRAP
PACKAGES=()
while IFS= read -r package; do
    case "$package" in ''|\#*) continue ;; esac
    # This pinned upstream library deliberately disables its upstream harness;
    # --all-targets would override test=false and re-enable those configurations.
    if [ "$MODE" = clippy ] && [ "$package" = embedded-tls ]; then continue; fi
    PACKAGES+=(-p "$package")
done < "$ROOT/.cargo/stable-host-packages"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/knytos-stable-host.XXXXXX")"
trap 'rmdir "$WORK"' EXIT
cd "$WORK"
ARGS=()
if [ "$MODE" = clippy ]; then ARGS=(--all-targets); fi
"$CARGO" "$MODE" --locked --manifest-path "$ROOT/Cargo.toml" \
    --target-dir "$ROOT/target/host-stable" "${PACKAGES[@]}" "${ARGS[@]}"
if [ "$MODE" = clippy ]; then
    "$CARGO" clippy --locked --manifest-path "$ROOT/crates/embedded-tls/Cargo.toml" \
        --target-dir "$ROOT/target/host-stable" --lib
fi
# Its library is stable; charged_allocator.rs is a separate nightly integration
# harness. Keep that full integration suite in run-host-tests.sh.
"$CARGO" "$MODE" --locked --manifest-path "$ROOT/crates/knytos-lifecycle/Cargo.toml" \
    --target-dir "$ROOT/target/host-stable" --lib
if [ "$MODE" = test ]; then
    "$CARGO" run --locked --quiet --manifest-path "$ROOT/tools/cluster-sign/Cargo.toml" \
        --target-dir "$ROOT/target/host-stable" -- selftest
fi
