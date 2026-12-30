#!/usr/bin/env python3
"""Exercise the immutable catalog and backing policy without firmware pointers."""
from pathlib import Path
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]
channel = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
rustc = subprocess.check_output(["rustup", "which", "--toolchain", channel, "rustc"], text=True).strip()
with tempfile.TemporaryDirectory(prefix="knytos-acpi-catalog-") as temporary:
    source = Path(temporary) / "catalog.rs"
    source.write_text(f'''pub mod sdt {{
    #[path = "{ROOT}/crates/catten/src/environment/acpi/sdt/early.rs"] pub mod early;
}}
#[path = "{ROOT}/crates/catten/src/environment/acpi/catalog.rs"] pub mod catalog;
#[path = "{ROOT}/crates/catten/src/environment/acpi/capture.rs"] pub mod capture;
''')
    binary = Path(temporary) / "catalog"
    subprocess.run([rustc, "--edition=2024", "--test", "-D", "warnings", str(source), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, timeout=15)
