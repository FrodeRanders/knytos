#!/usr/bin/env python3
"""Build and qualify the public captured-installation kernel handoff fixture."""
import tomllib
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HOST_TOOLCHAIN = tomllib.loads((ROOT / "tools/cluster-sign/rust-toolchain.toml").read_text())["toolchain"]["channel"]

def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded

def run(command, log, *, cwd=ROOT, env=None, timeout=600):
    with log.open("ab") as stream:
        child = subprocess.Popen([str(x) for x in command], cwd=cwd, env=env,
                                 stdout=stream, stderr=stream, start_new_session=True)
        try:
            status = child.wait(timeout=timeout)
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
        if status != 0:
            raise RuntimeError(f"command failed with status {status}: {command[0]}")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--openssl", type=Path, default=Path(shutil.which("openssl") or "openssl"))
    parser.add_argument("--cases", help="comma-separated handoff cases, default all registered cases")
    args = parser.parse_args()
    guard = module("guard", "run-boot-guard-test.py")
    cases = args.cases.split(",") if args.cases else list(guard.HANDOFF_CASES)
    if len(set(cases)) != len(cases) or not cases or set(cases) - guard.HANDOFF_CASES.keys():
        parser.error("cases must be unique handoff case names")
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {"passed": False, "scope": "public enrolled x86 guard/TPM/captured volume to kernel authority and management preparation; no production enrollment, custody, verifier rollback or network TLS qualification"}
    sources = ["Cargo.toml", "Cargo.lock", "tools/cluster-sign/rust-toolchain.toml", "rust-toolchain.toml", "dependencies.lock", "crates/catten/Cargo.toml", "crates/catten/build.rs", "scripts/run-boot-handoff-test.py", "scripts/prepare-management-tls-fixture.py", "scripts/build-knytos-services-x86_64.sh", "scripts/sign-service-elfs.sh", "crates/knytos-launch/src/trust/installation/handoff.rs", "crates/knytos-launch/examples/generate_boot_handoff_management.rs"]
    sources += [str(p.relative_to(ROOT)) for p in sorted((ROOT / "crates/catten/src").rglob("*.rs"))]
    sources += ["crates/knytos-launch/examples/support/recipient.rs"]
    result["sources_sha256"] = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sources}
    log = output / "preparation.log"
    environment = dict(os.environ, KNYTOS_TRUST_MODE="development", CARGO_NET_OFFLINE="true")
    for key in ("KNYTOS_MANAGEMENT_TLS_RESOURCE", "KNYTOS_BOOT_TEST_INSTALLED_POLICY"):
        environment.pop(key, None)
    environment["PATH"] = str(args.openssl.resolve().parent) + os.pathsep + os.environ["PATH"]
    try:
        with tempfile.TemporaryDirectory(prefix="kernel-handoff-", dir=ROOT / "target") as temporary:
            private = Path(temporary)
            private.chmod(0o700)
            run([ROOT / "scripts/build-knytos-services-x86_64.sh", "--mode", "test"], log, env=environment)
            bundle = private / "bundle"
            shutil.copytree(ROOT / "target/embedded-services/x86_64-unknown-none", bundle)
            key = private / "artifact-key.hex"
            run([ROOT / "target/secure-boot-tools/venv/bin/python", "-c", "import os,sys; from pathlib import Path; from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey; seed=bytes([20])*32; public=Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes_raw(); fd=os.open(sys.argv[1], os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600); os.write(fd,(seed+public).hex().encode()+b'\\n'); os.close(fd)", key], log)
            environment["CLUSTER_SIGN_KEY_FILE"] = str(key)
            run([ROOT / "scripts/sign-service-elfs.sh", bundle], log, env=environment)
            environment["KNYTOS_X86_64_SERVICE_BUNDLE"] = str(bundle)
            run(["cargo", "build", "--locked", "-p", "catten", "--target", "target_specs/x86_64-unknown-none-knytos.json", "--release", "--no-default-features", "--features", "acpi,boot_handoff_test"], log, env=environment)
            kernel = private / "kernel.elf"
            shutil.copyfile(ROOT / "target/x86_64-unknown-none-knytos/release/knytos", kernel)
            run(["python3", ROOT / "scripts/check-kernel-asm-sections.py", kernel], log)
            result["kernel_sha256"] = hashlib.sha256(kernel.read_bytes()).hexdigest()
            result["bundle_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(bundle.glob("*.elf"))}
            credentials = private / "credentials"
            credential_script = ROOT / "scripts/prepare-management-tls-fixture.py"
            run(["python3", "-B", "-c", "import importlib.util,sys; from pathlib import Path; spec=importlib.util.spec_from_file_location('credentials',sys.argv[1]); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.prepare_credentials(Path(sys.argv[2]))", credential_script, credentials], log, env=environment)
            resources = private / "resources"
            run(["cargo", f"+{HOST_TOOLCHAIN}", "run", "--locked", "--offline", "--manifest-path", ROOT / "crates/knytos-launch/Cargo.toml", "--example", "generate_boot_handoff_management", "--", credentials, resources], log, cwd="/private/tmp" if Path("/private/tmp").exists() else "/tmp", env=environment)
            result["public_certificates_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(credentials.glob("*.der")) if p.name != "server-key.der"}
            # The guard owns its container and every guest. Invoke it in this
            # process so interruption unwinds both owners before private disposal.
            previous = sys.argv
            try:
                sys.argv = ["run-boot-guard-test.py", "--output", str(output / "guest"), "--kernel", str(kernel), "--openssl", str(args.openssl), "--management-resources", str(resources), "--timeout", "180", "--cases", ",".join(cases)]
                guard.main()
            finally:
                sys.argv = previous
            guest = json.loads((output / "guest/results.json").read_text())
            if not guest["passed"] or [r["case"] for r in guest["results"]] != cases:
                raise RuntimeError("incomplete kernel handoff campaign")
            result["results"] = guest["results"]
            result["passed"] = True
    except BaseException as error:
        result["error"] = type(error).__name__ + ": " + str(error)
        raise
    finally:
        (output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Kernel handoff campaign passed. Evidence in", output)

if __name__ == "__main__":
    main()
