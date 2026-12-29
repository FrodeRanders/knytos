#!/usr/bin/env python3
"""Exercise the production bounded MADT/GIC parser and affinity resolver."""
from pathlib import Path
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]

def run():
    channel = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
    rustc = subprocess.check_output(
        ["rustup", "which", "--toolchain", channel, "rustc"], text=True).strip()
    source = ROOT / "crates/catten/src/environment/acpi/sdt/madt/gic.rs"
    with tempfile.TemporaryDirectory(prefix="knytos-arm-gic-") as temporary:
        executable = Path(temporary) / "gic"
        subprocess.run([rustc, "--edition=2024", "--test", "-D", "warnings", str(source),
                        "-o", str(executable)], cwd=temporary, check=True)
        subprocess.run([str(executable)], check=True, timeout=15)

if __name__ == "__main__":
    run()
