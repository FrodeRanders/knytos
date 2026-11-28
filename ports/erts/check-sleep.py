#!/usr/bin/env python3
"""Exercise native sleep arithmetic and terminal faults with an independent clock."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    binary = out / "host"
    flags = ["clang", "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", "-fno-builtin",
             "-fsanitize=undefined", "-fno-sanitize-recover=all",
             "-I", str(ROOT / "ports/erts"), "-I", str(ROOT / "ports/libc/include")]
    source = ROOT / "ports/erts/tests/sleep-host.c"
    with (out / "host-build.txt").open("w") as log:
        subprocess.run([*flags, "-DKNYTOS_NATIVE_WORKERS", source, "-o", binary],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    cases = []
    for mode in range(15):
        with (out / f"host-{mode}.txt").open("w") as log:
            result = subprocess.run([binary, str(mode)], stdout=log, stderr=subprocess.STDOUT, timeout=5)
        expected = 0 if mode < 6 else 42
        if result.returncode != expected:
            raise SystemExit(f"Native sleep mode {mode}: unexpected exit {result.returncode}")
        cases.append(dict(mode=mode, status=result.returncode))
    with (out / "reject-profile.txt").open("w") as log:
        rejection = subprocess.run([*flags, "-fsyntax-only", source], stdout=log, stderr=subprocess.STDOUT)
    diagnostic = "Native ERTS sleep requires participant private completion queues"
    if rejection.returncode == 0 or diagnostic not in (out / "reject-profile.txt").read_text():
        raise SystemExit("Native sleep profile rejection failed")
    paths = [Path(__file__).resolve(), source, ROOT / "ports/erts/knytos_erts_sleep.h"]
    result = dict(schema="knytos.erts-sleep-check.v1", host_cases=cases, profile_rejection=diagnostic,
                  inputs_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Verified 15 native sleep boundary/fault cases and profile rejection")


if __name__ == "__main__":
    main()
