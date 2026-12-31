#!/usr/bin/env python3
"""Qualify sealed recipient release and a boot-time write fence in a host TPM."""
import argparse
import tomllib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
HOST_TOOLCHAIN = tomllib.loads((ROOT / "tools/cluster-sign/rust-toolchain.toml").read_text())["toolchain"]["channel"]
IMAGE = "knytos-boot-guard-test:local"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--openssl", type=Path, default=Path(shutil.which("openssl") or "openssl"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {"passed": False, "scope": "host-injected measurements, real TPM policy-only recipient release and boot-time NV write locks; no native boot/custody qualification"}
    paths = ["Cargo.toml", "Cargo.lock", "tools/cluster-sign/rust-toolchain.toml", "rust-toolchain.toml", "scripts/run-boot-recipient-tpm-test.py", "scripts/boot-recipient-test-worker.py", "scripts/prepare-management-tls-fixture.py", "docker/boot-guard-test/Dockerfile", "crates/knytos-launch/Cargo.toml"]
    paths += ["scripts/tests/test-boot-recipient-policy.py"]
    paths += [str(p.relative_to(ROOT)) for base in (ROOT / "crates/knytos-launch/src", ROOT / "crates/knytos-launch/examples") for p in sorted(base.rglob("*.rs"))]
    result["sources_sha256"] = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}
    preparation = output / "preparation.log"
    environment = dict(os.environ, CARGO_NET_OFFLINE="true")
    environment["PATH"] = str(args.openssl.resolve().parent) + os.pathsep + os.environ["PATH"]
    def run(command, *, timeout=120, cwd=ROOT, rejection=None):
        completed = subprocess.run([str(x) for x in command], cwd=cwd, env=environment, capture_output=True, timeout=timeout)
        with preparation.open("ab") as log:
            log.write(completed.stdout + completed.stderr)
        if rejection is None:
            completed.check_returncode()
        elif completed.returncode == 0 or rejection not in completed.stderr:
            raise RuntimeError("missing exact fixture input rejection")
        return completed.stdout
    def example(name, *arguments, rejection=None):
        return run(["cargo", f"+{HOST_TOOLCHAIN}", "run", "--locked", "--offline", "--manifest-path", ROOT / "crates/knytos-launch/Cargo.toml", "--example", name, "--", *arguments], timeout=300, cwd="/private/tmp" if Path("/private/tmp").exists() else "/tmp", rejection=rejection)
    container = "knytos-recipient-" + uuid.uuid4().hex
    try:
        run(["docker", "build", "-t", IMAGE, ROOT / "docker/boot-guard-test"], timeout=300)
        result["image_id"] = json.loads(run(["docker", "image", "inspect", IMAGE]))[0]["Id"]
        with tempfile.TemporaryDirectory(prefix="boot-recipient-", dir=ROOT / "target") as temporary:
            private = Path(temporary)
            private.chmod(0o700)
            key = private / "recipient.key"
            key.write_bytes(os.urandom(32))
            key.chmod(0o600)
            for name in ("loader", "configuration", "kernel"):
                (private / name).write_bytes(("host recipient fixture " + name).encode())
            run(["python3", "-B", "-c", "import importlib.util,sys; from pathlib import Path; s=importlib.util.spec_from_file_location('credentials',sys.argv[1]); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); m.prepare_credentials(Path(sys.argv[2]))", ROOT / "scripts/prepare-management-tls-fixture.py", private / "credentials"])
            example("generate_boot_handoff_management", private / "credentials", private / "resources", key)
            example("generate_boot_guard_fixture", private / "selection", private / "loader", private / "configuration", private / "kernel", private / "resources/good.bin", key)
            result["public_inputs_sha256"] = {name: hashlib.sha256((private / name).read_bytes()).hexdigest() for name in ("loader", "configuration", "kernel", "resources/good.bin", "selection/installation.bin", "selection/policy.bin", "selection/slot0.bin", "selection/slot1.bin")}
            # Only public policy/state and the encrypted management resource are
            # evidence. Private keys, released bytes and TPM state stay owned.
            public = output / "public"
            public.mkdir()
            for source, target in (("selection/installation.bin", "installation.bin"), ("selection/policy.bin", "policy.bin"), ("resources/good.bin", "management.sealed")):
                shutil.copyfile(private / source, public / target)
            try:
                run(["docker", "run", "--detach", "--network", "none", "--name", container, "--mount", f"type=bind,src={private},dst=/fixture,readonly", result["image_id"]])
                run(["docker", "cp", ROOT / "scripts/boot-recipient-test-worker.py", f"{container}:/tmp/worker.py"])
                try:
                    run(["docker", "exec", container, "python3", "/tmp/worker.py"], timeout=300)
                finally:
                    run(["docker", "cp", f"{container}:/tmp/evidence/.", output])
                worker = json.loads((output / "results.json").read_text())
                spec = importlib.util.spec_from_file_location("recipient_worker", ROOT / "scripts/boot-recipient-test-worker.py")
                worker_module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(worker_module)
                if not worker["passed"] or tuple(item["case"] for item in worker["results"]) != worker_module.RELEASE_CASES or not all(item["passed"] for item in worker["results"]):
                    raise RuntimeError("incomplete recipient policy campaign")
                run(["docker", "cp", f"{container}:/tmp/recipient-private/released.key", private / "released.key"])
                (private / "released.key").chmod(0o600)
                checked = example("check_boot_recipient", private, private / "released.key")
                if checked != b"TPM recipient authenticated installed management resource\n":
                    raise RuntimeError("released recipient did not authenticate installed management")
                result["results"] = worker["results"] + [{"case": "released-key-opens-authenticated-management", "passed": True}]
                wrong = private / "wrong.key"
                wrong.write_bytes(bytes([77]) * 32)
                wrong.chmod(0o600)
                example("check_boot_recipient", private, wrong, rejection=b"released key does not match installed recipient")
                result["results"].append({"case": "wrong-recipient-rejected", "passed": True})
                for size, diagnostic in ((31, b"UnexpectedEof"), (33, b"recipient key must contain exactly 32 bytes")):
                    wrong.write_bytes(bytes(size))
                    example("check_boot_recipient", private, wrong, rejection=diagnostic)
                    result["results"].append({"case": "recipient-length-" + str(size) + "-rejected", "passed": True})
                result["passed"] = True
            finally:
                cleanup = subprocess.run(["docker", "rm", "--force", container], capture_output=True, timeout=60)
                if cleanup.returncode and b"No such container" not in cleanup.stderr:
                    result["passed"] = False
                    raise RuntimeError("unconfirmed recipient fixture disposal")
    except BaseException as error:
        result["error"] = type(error).__name__ + ": " + str(error)
        raise
    finally:
        # Preserve the worker's result independently of the enclosing owner.
        worker_result = output / "results.json"
        if worker_result.exists():
            worker_result.replace(output / "worker-results.json")
        (output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print("TPM recipient release qualification passed. Evidence in", output)


if __name__ == "__main__":
    main()
