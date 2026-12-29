#!/usr/bin/env python3
"""Exercise the production early ACPI directory and virtual-timer profile."""
from pathlib import Path
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]
channel = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
rustc = subprocess.check_output(
    ["rustup", "which", "--toolchain", channel, "rustc"], text=True).strip()
with tempfile.TemporaryDirectory(prefix="knytos-arm-boot-") as temporary:
    for name, relative in [("early", "acpi/sdt/early.rs"), ("timer", "arm_timer.rs")]:
        source = ROOT / "crates/catten/src/environment" / relative
        executable = Path(temporary) / name
        subprocess.run([rustc, "--edition=2024", "--test", "-D", "warnings", str(source),
                        "-o", str(executable)], cwd=temporary, check=True)
        subprocess.run([str(executable)], check=True, timeout=15)
