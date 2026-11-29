#!/usr/bin/env python3
"""Check real common signed formatting with UBSan and an unpatched control."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform-build", type=Path, required=True)
    parser.add_argument("--otp-source", type=Path, required=True)
    parser.add_argument("--otp-revision", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    tree = args.platform_build.resolve() / "otp"
    relative = "erts/lib_src/common/erl_printf_format.c"
    current = tree / relative
    driver = ROOT / "ports/erts/tests/format-limits-host.c"
    baseline = out / "baseline.c"
    baseline.write_bytes(subprocess.check_output([
        "git", "-C", args.otp_source, "show", args.otp_revision + ":" + relative]))
    flags = ["clang", "-std=c11", "-O2", "-Wall", "-Werror", "-fsanitize=undefined",
             "-fno-sanitize-recover=all", "-DERTS_KNYTOS",
             "-I", str(tree / "erts/include/internal"),
             "-I", str(tree / "erts/include/aarch64-unknown-knytos")]
    commands = {}
    cases = []
    for name, source in (("native", current), ("baseline", baseline)):
        binary = out / name
        commands[name] = [*flags, str(driver), str(source), "-o", str(binary)]
        with (out / (name + "-build.txt")).open("w") as log:
            subprocess.run(commands[name], stdout=log, stderr=subprocess.STDOUT, check=True)
        for mode in (range(7) if name == "native" else (0,)):
            with (out / f"{name}-{mode}.txt").open("w") as log:
                status = subprocess.run([binary, str(mode)], stdout=log, stderr=subprocess.STDOUT, timeout=5).returncode
            if name == "native":
                if status:
                    raise SystemExit(f"Native signed format mode {mode} failed")
                cases.append(dict(mode=mode, status=status))
            elif not status or "cannot be represented" not in (out / f"{name}-{mode}.txt").read_text():
                raise SystemExit("Unpatched signed-negation control did not reject")
    result = dict(schema="knytos.erts-format-limits.v1", native_cases=cases,
        baseline_rejection="signed minimum negation cannot be represented", commands=commands,
        common_source_sha256=digest(current), baseline_source_sha256=digest(baseline),
        inputs_sha256={str(p.relative_to(ROOT)):digest(p) for p in (Path(__file__).resolve(), driver)})
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Verified seven native signed-format limit modes and unpatched UBSan rejection")


if __name__ == "__main__":
    main()
