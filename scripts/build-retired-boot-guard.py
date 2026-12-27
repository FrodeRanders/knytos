#!/usr/bin/env python3
"""Build a pinned historical public guard solely for firmware retirement tests."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
REVISION = "ff661e92f410d96e8adf06b65f72000f1c85e709"


def git(*arguments):
    return subprocess.check_output(["git", *arguments], cwd=ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    paths = git("ls-tree", "-r", "--name-only", REVISION, "--", "crates/knytos-launch", "tools/boot-guard", "Cargo.lock").decode().splitlines()
    sources = {}
    for name in paths:
        data = git("show", REVISION + ":" + name)
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        sources[name] = hashlib.sha256(data).hexdigest()
    original_lock = tomllib.loads((output / "Cargo.lock").read_text())
    manifest = git("show", REVISION + ":Cargo.toml").decode()
    profiles = manifest[manifest.index("[profile.dev]"):]
    for profile in ("dev", "release"):
        for package in ("knytos-services", "knytos-user"):
            profiles = profiles.replace(f'[profile.{profile}.package.{package}]\nopt-level = "s"\n', "")
    workspace = '[workspace]\nmembers = ["crates/knytos-launch", "tools/boot-guard"]\nresolver = "3"\n\n' + profiles
    (output / "Cargo.toml").write_text(workspace)
    result = {"passed": False, "revision": REVISION, "source_sha256": sources,
              "isolated_workspace_sha256": hashlib.sha256(workspace.encode()).hexdigest()}
    try:
        # Cargo prunes unrelated workspace packages from the seeded lockfile.
        # Require every remaining source/version/checksum to match that seed.
        command = ["cargo", "+nightly-2026-11-14", "build", "--offline", "--manifest-path", str(output / "tools/boot-guard/Cargo.toml"), "--target", "x86_64-unknown-uefi", "--features", "public-fixture", "--bin", "knytos-boot-guard"]
        with tempfile.TemporaryDirectory(prefix="retired-guard-cwd-") as cwd, (output / "build.log").open("wb") as log:
            subprocess.run(command, cwd=cwd, stdout=log, stderr=log, check=True, timeout=300)
        identity = lambda package: (package["name"], package["version"], package.get("source"), package.get("checksum"))
        lock = tomllib.loads((output / "Cargo.lock").read_text())
        if not set(map(identity, lock["package"])) <= set(map(identity, original_lock["package"])):
            raise RuntimeError("historical dependency identity changed")
        binary = output / "target/x86_64-unknown-uefi/debug/knytos-boot-guard.efi"
        result.update(passed=True, lockfile_sha256=hashlib.sha256((output / "Cargo.lock").read_bytes()).hexdigest(),
                      binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(), dependency_count=len(lock["package"]))
    finally:
        (output / "provenance.json").write_text(json.dumps(result, indent=2) + "\n")
    print(binary)


if __name__ == "__main__":
    main()
