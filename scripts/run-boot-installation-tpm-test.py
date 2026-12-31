#!/usr/bin/env python3
"""Disposable host software-TPM qualification, without native boot or custody."""
import argparse
import tomllib
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
HOST_TOOLCHAIN = tomllib.loads((ROOT / "tools/cluster-sign/rust-toolchain.toml").read_text())["toolchain"]["channel"]
IMAGE = "knytos-boot-trust-test:local"


def run(command, *, timeout=60, data=None):
    return subprocess.run(command, input=data, capture_output=True, check=True, timeout=timeout).stdout


WRAPPER = '''#!/usr/bin/env python3
import os, subprocess, sys, time
container = os.environ["KNYTOS_TPM_CONTAINER"]
if sys.argv[1:] == ["restart-fixture"]:
    subprocess.run(["docker", "restart", "--time", "2", container], check=True, stdout=subprocess.DEVNULL, timeout=30)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        ready = subprocess.run(["docker", "exec", container, "tpm2_getcap", "properties-fixed"], capture_output=True, timeout=5)
        if ready.returncode == 0:
            sys.exit(0)
        time.sleep(0.1)
    sys.exit("TPM restart readiness deadline")
os.execvp("docker", ["docker", "exec", "-i", container, *sys.argv[1:]])
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new evidence directory")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {"passed": False, "scope": "host software TPM, no kernel boot, no physical power-loss or recipient custody"}
    paths = ["Cargo.lock", "tools/cluster-sign/rust-toolchain.toml", "docker/boot-trust-test/Dockerfile", "scripts/run-boot-installation-tpm-test.py",
             "crates/knytos-launch/src/trust/installation.rs", "crates/knytos-launch/src/trust/installation/nv.rs",
             "crates/knytos-launch/tests/installation_tpm.rs", "crates/knytos-launch/tests/installation_nv.rs",
             "crates/knytos-launch/tests/support/installation.rs"]
    result["inputs_sha256"] = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}
    try:
        (output / "image-build.log").write_bytes(run(["docker", "build", "-t", IMAGE, str(ROOT / "docker/boot-trust-test")], timeout=300))
        image = json.loads(run(["docker", "image", "inspect", IMAGE]))[0]
        result["image_id"] = image["Id"]
        with tempfile.TemporaryDirectory(prefix="knytos-tpm-", dir=ROOT / "target") as temporary:
            private = Path(temporary)
            for name in ("nv.auth", "owner.auth"):
                path = private / name
                path.write_bytes(os.urandom(32))
                path.chmod(0o600)
            wrapper = private / "tpm-command"
            wrapper.write_text(WRAPPER)
            wrapper.chmod(0o700)
            container = "knytos-installation-" + uuid.uuid4().hex
            try:
                run(["docker", "run", "--detach", "--network", "none", "--name", container,
                     "--mount", f"type=bind,src={private},dst=/fixture,readonly", result["image_id"]])
                def tool(*command, data=None):
                    return run(["docker", "exec", "-i", container, *command], data=data)
                deadline = time.monotonic() + 15
                while True:
                    try:
                        tool("tpm2_getcap", "properties-fixed")
                        break
                    except subprocess.CalledProcessError:
                        if time.monotonic() >= deadline:
                            raise RuntimeError("initial TPM readiness deadline")
                        time.sleep(0.1)
                tool("tpm2_changeauth", "-c", "owner", "file:/fixture/owner.auth")
                for index, size, attributes in [
                    ("0x1500040", "8", "authread|authwrite|nt=counter|no_da"),
                    ("0x1500041", "552", "authread|authwrite|writeall|no_da"),
                    ("0x1500042", "552", "authread|authwrite|writeall|no_da"),
                    ("0x1500043", "552", "authread|authwrite|ownerread|no_da"),
                ]:
                    tool("tpm2_nvdefine", "-C", "o", "-P", "file:/fixture/owner.auth", "-p", "file:/fixture/nv.auth", "-s", size, "-a", attributes, index)
                    if index != "0x1500040":
                        tool("tpm2_nvwrite", "-P", "file:/fixture/nv.auth", "-i", "-", index, data=bytes(552))
                tool("tpm2_nvincrement", "-P", "file:/fixture/nv.auth", "0x1500040")
                (output / "nv-public.txt").write_bytes(tool("tpm2_nvreadpublic"))
                (output / "packages.txt").write_bytes(tool("dpkg-query", "-W", "swtpm", "libtpms0", "tpm2-tools", "libtss2-esys-3.0.2-0"))
                environment = dict(os.environ, KNYTOS_TPM_CONTAINER=container, KNYTOS_TPM_WRAPPER=str(wrapper), KNYTOS_TPM_LOCK=str(private / "installation.lock"))
                command = ["cargo", f"+{HOST_TOOLCHAIN}", "test", "--locked", "--offline", "--manifest-path", str(ROOT / "crates/knytos-launch/Cargo.toml"), "--test", "installation_tpm", "--", "--ignored", "--test-threads=1", "--nocapture"]
                result["command"] = command
                with (output / "test.log").open("wb") as log:
                    child = subprocess.Popen(command, cwd="/private/tmp" if Path("/private/tmp").exists() else "/tmp", env=environment, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                    try:
                        code = child.wait(timeout=300)
                    finally:
                        if child.poll() is None:
                            os.killpg(child.pid, signal.SIGTERM)
                            try:
                                child.wait(timeout=10)
                            except subprocess.TimeoutExpired:
                                os.killpg(child.pid, signal.SIGKILL)
                                child.wait()
                if code != 0:
                    raise RuntimeError(f"TPM integration test exited {code}")
                log = (output / "test.log").read_text()
                if "test result: ok. 1 passed; 0 failed" not in log or "TPM installation passed:" not in log:
                    raise RuntimeError("missing complete TPM result")
                result["passed"] = True
            finally:
                # Retain this unique name before submitting creation. Cleanup
                # also runs if the Docker creation response was lost.
                cleanup = subprocess.run(["docker", "rm", "--force", container], capture_output=True, timeout=60)
                if cleanup.returncode and b"No such container" not in cleanup.stderr:
                    result["passed"] = False
                    result["cleanup_error"] = cleanup.stderr.decode(errors="replace")
                    raise RuntimeError("could not confirm disposal of the TPM fixture")
    except BaseException as error:
        result["error"] = type(error).__name__ + ": " + str(error)
        if isinstance(error, subprocess.CalledProcessError):
            (output / "failure.txt").write_bytes(error.stderr or b"")
        raise
    finally:
        (output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print("TPM installation test passed. Evidence in", output)


if __name__ == "__main__":
    main()
