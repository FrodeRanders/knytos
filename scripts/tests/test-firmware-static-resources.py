#!/usr/bin/env python3
"""Exercise the production FADT/PSCI and MADT I/O APIC parsers."""
from pathlib import Path
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]
channel = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
rustc = subprocess.check_output(
    ["rustup", "which", "--toolchain", channel, "rustc"], text=True).strip()
with tempfile.TemporaryDirectory(prefix="knytos-static-firmware-") as temporary:
    for name in ["fadt", "madt/ioapic"]:
        source = ROOT / "crates/catten/src/environment/acpi/sdt" / f"{name}.rs"
        executable = Path(temporary) / Path(name).name
        subprocess.run([rustc, "--edition=2024", "--test", "-D", "warnings", str(source),
                        "-o", str(executable)], cwd=temporary, check=True)
        subprocess.run([str(executable)], check=True, timeout=15)

    actual = ROOT / "crates/catten/src/cpu/isa/x86_64/interrupts/ioapic/mod.rs"
    fixture = (ROOT / "scripts/tests/fixtures/ioapic-registers.rs").read_text().replace("@ROOT@", str(ROOT))
    harness = Path(temporary) / "registers.rs"
    binary = Path(temporary) / "registers"

    def compile_adapter(path):
        harness.write_text(fixture.replace("@IOAPIC@", str(path)))
        subprocess.run([rustc, "--edition=2024", "--test", "-D", "warnings", str(harness),
                        "-o", str(binary)], cwd=temporary, check=True)

    compile_adapter(actual)
    subprocess.run([str(binary), "--test-threads=1"], check=True, timeout=15)
    # Reintroduce the old half-word masking in a private copy. The actual
    # adapter model must detect destination loss, not merely compare metadata.
    old = Path(temporary) / "old-adapter.rs"
    source = actual.read_text()
    assert source.count("let high = (value >> 32) as u32;") == 1
    old.write_text(source.replace("let high = (value >> 32) as u32;",
                                  "let high = ((value & u64::from(u32::MAX)) >> 32) as u32;"))
    child = actual.parent / "redirection_table_entry.rs"
    (Path(temporary) / child.name).write_text(child.read_text())
    compile_adapter(old)
    rejected = subprocess.run([str(binary), "--exact",
                               "destination_and_control_survive_masked_half_word_publication", "--nocapture"],
                              capture_output=True, text=True, timeout=15)
    assert rejected.returncode != 0 and "assertion" in rejected.stdout + rejected.stderr
    print("Former upper-word masking control rejected by the production adapter model.")
