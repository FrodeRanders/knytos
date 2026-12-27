#!/usr/bin/env python3
"""Disposable native UEFI/TCG2 qualification. Public fixtures, no recipient custody."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "knytos-boot-guard-test:local"
CASES = {
    "valid": "success",
    "valid-no-management": "success",
    "returning-child": "Returned",
    "limine-device": "kernel-entry",
    "missing-tpm": "TpmUnavailable",
    "missing-index": "State(TpmResponse(395))",
    "wrong-attributes": "State(InvalidNvIndex)",
    "wrong-authorization": "State(TpmResponse(2466))",
    "counter-ahead": "State(Storage)",
    "corrupt-record": "State(MalformedRecord)",
    "policy-signature": "State(Policy(InvalidSignature))",
    "loader-tamper": "State(ArtifactMismatch)",
    "config-tamper": "State(ArtifactMismatch)",
    "kernel-tamper": "State(ArtifactMismatch)",
    "management-tamper": "State(ArtifactMismatch)",
    "management-missing": "State(ArtifactMismatch)",
    "unsigned-guard": "firmware",
    "foreign-guard": "firmware",
    "unsigned-child": "Load(ACCESS_DENIED)",
}
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def observed_result(raw, expected):
    text = ANSI.sub("", raw.decode("utf-8", errors="replace"))
    def marker(message):
        return re.search(r"^" + re.escape(message) + r"\r?\n", text, re.MULTILINE)
    entered = marker("KNYTOS_BOOT_SENTINEL entered")
    verified = marker("KNYTOS_BOOT_SENTINEL snapshot verified")
    selected = marker("KNYTOS_BOOT_GUARD selected policy=7")
    banner = marker("KNYTOS_BOOT_GUARD public-fixture")
    rejected = "KNYTOS_BOOT_GUARD rejected " in text
    if "KNYTOS_BOOT_SENTINEL rejected " in text:
        raise RuntimeError("snapshot consumer rejected")
    if "panicked" in text or "PANIC" in text or "Kernel panic:" in text:
        raise RuntimeError("unexpected guest panic")
    if expected == "kernel-entry":
        entry = re.search(r"^(?:\[\+\s+[0-9]+\.[0-9]+\] )?KNYTOS_BOOT_MODE=(minimal|test)\r?\n", text, re.MULTILINE)
        if rejected:
            raise RuntimeError("Limine compatibility guard rejected")
        if entry and (not banner or not selected or not banner.start() < selected.start() < entry.start()):
            raise RuntimeError("kernel entry lacks guard selection")
        return bool(entry)
    if expected == "success":
        if rejected:
            raise RuntimeError("positive guard rejected")
        if entered and (not banner or not selected or not verified or not banner.start() < selected.start() < verified.start() < entered.start()):
            raise RuntimeError("child entered without prior guard selection")
        return bool(entered and selected)
    if entered:
        raise RuntimeError("rejected case entered child image")
    if expected == "firmware":
        if "KNYTOS_BOOT_GUARD public-fixture" in text:
            raise RuntimeError("untrusted guard executed")
        return bool(re.search(r"BdsDxe: failed to load Boot[0-9A-Fa-f]+ .*USB.*: (Security Violation|Access Denied)\r?\n", text))
    if selected and not (expected.startswith("Load(") or expected == "Returned"):
        raise RuntimeError("rejected input reached boot selection")
    if rejected:
        reason = re.escape(expected)
        rejected_line = re.search(r"^KNYTOS_BOOT_GUARD rejected " + reason + r"\r?\n", text, re.MULTILINE)
        if not rejected_line:
            # A partial line cannot establish either rejection or its reason.
            if re.search(r"^KNYTOS_BOOT_GUARD rejected .*\n", text, re.MULTILINE):
                raise RuntimeError("guard rejected for an unexpected reason")
            return False
        stopped = re.search(r"^KNYTOS_BOOT_GUARD stopped " + reason + r"\r?\n", text, re.MULTILINE)
        if not banner or banner.start() >= rejected_line.start():
            raise RuntimeError("rejection lacks guard entry")
        if expected.startswith("Load(") or expected == "Returned":
            retired = marker("KNYTOS_BOOT_GUARD snapshot retired")
            if not selected or not retired or retired.start() >= rejected_line.start():
                return False
            if expected == "Returned":
                returned = marker("KNYTOS_BOOT_SENTINEL returned")
                if not verified or not returned or not selected.start() < verified.start() < returned.start() < retired.start():
                    return False
        return bool(stopped and stopped.start() > rejected_line.start())
    return False


def run(command, *, timeout=120, cwd=ROOT, log=None):
    result = subprocess.run([str(x) for x in command], cwd=cwd, capture_output=True, timeout=timeout)
    if log is not None:
        with log.open("ab") as stream:
            stream.write(result.stdout + result.stderr)
    result.check_returncode()
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kernel", type=Path, required=True, help="hashed input only, child is a UEFI sentinel")
    parser.add_argument("--tools-dir", type=Path, default=ROOT / "target/secure-boot-tools")
    parser.add_argument("--openssl", default="openssl")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--cases", default=",".join(CASES))
    args = parser.parse_args()
    cases = args.cases.split(",")
    if not cases or len(set(cases)) != len(cases) or set(cases) - CASES.keys():
        parser.error("cases must be unique known names")
    if not 1 <= args.timeout <= 300:
        parser.error("timeout must be between 1 and 300 seconds")
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {"passed": False, "scope": "native x86 UEFI TCG2 with captured FAT16 boot volume and consuming child; optional Limine kernel entry compatibility only; public fixtures, no production authority or custody", "cases": cases}
    source_paths = ["Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "tools/boot-guard/Cargo.toml", "scripts/secure-boot-test-requirements.txt", "scripts/tests/test-boot-guard-results.py", "docker/boot-guard-test/Dockerfile", "scripts/run-boot-guard-test.py", "scripts/boot-guard-test-worker.py", "scripts/run-secure-boot-test.py", "crates/knytos-launch/src/trust/installation.rs", "crates/knytos-launch/src/trust/installation/nv.rs", "crates/knytos-launch/src/trust/installation/tpm2.rs", "crates/knytos-launch/examples/generate_boot_guard_fixture.rs"]
    source_paths += [str(p.relative_to(ROOT)) for p in sorted((ROOT / "tools/boot-guard").rglob("*.rs"))]
    result["sources_sha256"] = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in source_paths}
    preparation = output / "preparation.log"
    container = "knytos-boot-guard-" + uuid.uuid4().hex
    try:
        run(["docker", "build", "-t", IMAGE, ROOT / "docker/boot-guard-test"], timeout=300, log=preparation)
        result["image_id"] = json.loads(run(["docker", "image", "inspect", IMAGE]))[0]["Id"]
        with tempfile.TemporaryDirectory(prefix="boot-guard-", dir=ROOT / "target") as temporary:
            private = Path(temporary)
            private.chmod(0o700)
            fixture = private / "fixture"
            fixture.mkdir(mode=0o700)
            try:
                run(["docker", "run", "--detach", "--network", "none", "--name", container,
                     "--mount", f"type=bind,src={fixture},dst=/fixture,readonly", result["image_id"]])
                run(["docker", "cp", f"{container}:/usr/share/OVMF/OVMF_VARS_4M.fd", private / "template.fd"])
                spec = importlib.util.spec_from_file_location("secure_boot", ROOT / "scripts/run-secure-boot-test.py")
                secure_boot = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(secure_boot)
                certificates, variables = secure_boot.prepare_firmware_authority(private, output, private / "template.fd", args.openssl, args.tools_dir / "venv/bin/virt-fw-vars", preparation)
                (fixture / "vars.fd").write_bytes(variables.read_bytes())
                signer = args.tools_dir / "osslsigncode-build/osslsigncode"
                def sign(source, destination, role="db"):
                    run([signer, "sign", "-h", "sha256", "-certs", certificates[role][1], "-key", certificates[role][0], "-in", source, "-out", destination], log=preparation)
                run(["cargo", "+nightly-2026-11-14", "build", "--locked", "--offline", "--manifest-path", ROOT / "tools/boot-guard/Cargo.toml", "--target", "x86_64-unknown-uefi", "--features", "public-fixture"], timeout=300, cwd="/private/tmp" if Path("/private/tmp").exists() else "/tmp", log=preparation)
                binaries = ROOT / "target/x86_64-unknown-uefi/debug"
                sign(binaries / "knytos-boot-guard.efi", fixture / "guard.efi")
                sign(binaries / "knytos-boot-guard.efi", fixture / "foreign.efi", "foreign")
                sign(binaries / "knytos-boot-sentinel.efi", fixture / "loader.efi")
                (fixture / "unsigned-guard.efi").write_bytes((binaries / "knytos-boot-guard.efi").read_bytes())
                (fixture / "unsigned-child.efi").write_bytes((binaries / "knytos-boot-sentinel.efi").read_bytes())
                (fixture / "config").write_bytes(b"public fixture configuration\n")
                (fixture / "management").write_bytes(b"public fixture management resource\n")
                (fixture / "kernel").write_bytes(args.kernel.read_bytes())
                (fixture / "return-config").write_bytes(b"return-to-guard\n")
                selections = [("selection", "loader.efi", "config", "management"), ("unsigned-selection", "unsigned-child.efi", "config", "management"), ("return-selection", "loader.efi", "return-config", "management"), ("absent-selection", "loader.efi", "config", "-")]
                if "limine-device" in cases:
                    run([ROOT / "scripts/verify-limine.sh"], log=preparation)
                    sign(ROOT / "limine-binary/BOOTX64.EFI", fixture / "limine.efi")
                    kernel_hash = hashlib.blake2b((fixture / "kernel").read_bytes()).hexdigest()
                    (fixture / "limine-config").write_text("TIMEOUT: 0\nSERIAL: yes\nHASH_MISMATCH_PANIC: yes\nEDITOR_ENABLED: no\n/Knytos captured volume compatibility\n PROTOCOL: limine\n KERNEL_PATH: boot():/KERNEL.ELF#" + kernel_hash + "\n KASLR: no\n")
                    selections.append(("limine-selection", "limine.efi", "limine-config", "management"))
                for name, loader, config, management in selections:
                    run(["cargo", "+nightly-2026-11-14", "run", "--locked", "--offline", "--manifest-path", ROOT / "crates/knytos-launch/Cargo.toml", "--example", "generate_boot_guard_fixture", "--", fixture / name, fixture / loader, fixture / config, fixture / "kernel", "-" if management == "-" else fixture / management], timeout=300, cwd="/private/tmp" if Path("/private/tmp").exists() else "/tmp", log=preparation)
                (fixture / "nv.auth").write_bytes(bytes([55]) * 32)
                (fixture / "owner.auth").write_bytes(os.urandom(32))
                for path in fixture.rglob("*"):
                    if path.is_file():
                        path.chmod(0o600)
                result["artifacts_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in fixture.iterdir() if p.is_file() and p.suffix != ".auth"}
                result["firmware_sha256"] = run(["docker", "exec", container, "sha256sum", "/usr/share/OVMF/OVMF_CODE_4M.secboot.fd"]).decode().split()[0]
                (output / "packages.txt").write_bytes(run(["docker", "exec", container, "dpkg-query", "-W", "swtpm", "libtpms0", "tpm2-tools", "qemu-system-x86", "ovmf"]))
                run(["docker", "cp", ROOT / "scripts/boot-guard-test-worker.py", f"{container}:/tmp/worker.py"])
                run(["docker", "cp", ROOT / "scripts/run-boot-guard-test.py", f"{container}:/tmp/run-boot-guard-test.py"])
                try:
                    run(["docker", "exec", container, "python3", "/tmp/worker.py", ",".join(cases), str(args.timeout)], timeout=len(cases) * (args.timeout + 35) + 60, log=output / "campaign.log")
                finally:
                    run(["docker", "cp", f"{container}:/tmp/evidence/.", output])
                campaign = json.loads((output / "campaign.json").read_text())
                result["results"] = campaign["results"]
                if not campaign["passed"] or [r["case"] for r in campaign["results"]] != cases:
                    raise RuntimeError("incomplete guest campaign")
                result["passed"] = True
            finally:
                cleanup = subprocess.run(["docker", "rm", "--force", container], capture_output=True, timeout=60)
                if cleanup.returncode and b"No such container" not in cleanup.stderr:
                    result["passed"] = False
                    raise RuntimeError("unconfirmed fixture disposal")
    except BaseException as error:
        result["error"] = type(error).__name__ + ": " + str(error)
        if isinstance(error, subprocess.CalledProcessError):
            (output / "failure.txt").write_bytes(error.stderr or b"")
        raise
    finally:
        (output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"Passed {len(cases)} native boot guard cases. Evidence in {output}")


if __name__ == "__main__":
    main()
