#!/usr/bin/env python3
"""Check bounded wait observation publication, wrap, cap and concurrent snapshots."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[3]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    sources = [ROOT / "ports/erts" / name for name in
               ("erts_wait_probe.c", "erts_wait_probe.h", "tests/wait-probe-host.c", "tests/check-wait-probe.py",
                "ethr_event.c", "ethr_event.h", "erts_clock_reactor.c")]
    command = ["clang", "-std=c11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-pthread",
               "-fsanitize=undefined", "-fno-sanitize-recover=all", "-DKNYTOS_NATIVE_WORKERS",
               "-I", ROOT / "ports/erts", "-I", ROOT / "ports/libc/include",
               sources[0], sources[2], "-o", out / "probe"]
    syntax = ["clang", "-std=c11", "-Wall", "-Wextra", "-Werror", "-DKNYTOS_NATIVE_WORKERS",
              "-DERTS_KNYTOS_WAIT_DIAGNOSTICS", "-DERTS_KNYTOS_CLOCK_DIAGNOSTICS",
              "-I", ROOT / "ports/erts", "-I", ROOT / "ports/libc/include", "-fsyntax-only", sources[4], sources[6]]
    commands = [syntax, command] + [[out / "probe", str(i)] for i in range(9)]
    record = dict(inputs_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in sources + [ROOT / "ports/libc/include/knytos.h"]}, commands=[], cases=[])
    for index, command in enumerate(commands):
        command = list(map(str, command))
        record["commands"].append(command)
        with (out / f"case-{index}.txt").open("w") as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=30)
        if index >= 2:
            record["cases"].append(dict(name=("empty-and-rejection", "separate-ready-and-deadline",
                "ring-wrap", "capture-cap", "concurrent-coherent-snapshots", "early-deadline-evidence",
                "aggregate-overflow", "log-rejection", "log-truncation")[index-2], passed=True))
    (out / "result.json").write_text(json.dumps(record, indent=2) + "\n")
    print("Passed nine wait-probe cases under UBSan")


if __name__ == "__main__":
    main()
