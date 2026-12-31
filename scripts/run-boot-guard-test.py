#!/usr/bin/env python3
"""Disposable native UEFI/TCG2 qualification. Public fixtures, no recipient custody."""
import tomllib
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
HOST_TOOLCHAIN = tomllib.loads((ROOT / "tools/cluster-sign/rust-toolchain.toml").read_text())["toolchain"]["channel"]
IMAGE = "knytos-boot-guard-test:local"
GUARD_CASES = {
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
HANDOFF_CASES = {
    "handoff-present": "handoff-success-true",
    "handoff-absent": "handoff-success-false",
    "handoff-missing-record": "handoff-reject-modules rejected: MissingModule",
    "handoff-duplicate-config": "handoff-reject-modules rejected: DuplicateModule",
    "handoff-unknown": "handoff-reject-modules rejected: UnknownModule",
    "handoff-record-size": "handoff-reject-modules rejected: Size",
    "handoff-management-missing": "handoff-reject-selection rejected: ArtifactMismatch",
    "handoff-management-signature": "handoff-reject-management rejected: Signature",
    "handoff-management-policy": "handoff-reject-management rejected: WrongPolicy",
    "handoff-tpm-unlocked": "handoff-reject-TPM locked state rejected: InvalidNvIndex",
    "handoff-tpm-interface": "handoff-reject-TPM descriptor rejected: Profile",
    "handoff-tpm-record": "handoff-reject-TPM installation mismatch",
}
IMAGE_CASES = {
    "image-current": "success",
    "image-unsigned-current": "success",
    "image-foreign-current": "success",
    "image-other-guard": "firmware",
    "certificate-other-guard": "success",
    "image-retired-guard": "firmware",
    "certificate-retired-guard": "TpmUnavailable",
    "image-other-child": "Load(ACCESS_DENIED)",
    "certificate-other-child": "success",
    "image-unsigned-child": "success",
    "image-foreign-child": "success",
    "image-direct-child": "direct-child-rejected",
}
FENCE_CASES = {
    "fence-valid": "fence-held|success",
    "fence-returning-child": "fence-held|Returned",
    "fence-unsigned-child": "fence-held|Load(ACCESS_DENIED)",
    "fence-corrupt-record": "fence-held|State(MalformedRecord)",
    "fence-wrong-attributes": "fence-rejected-0|State(InvalidNvIndex)",
    "fence-unfenced-media": "fence-rejected-0|State(InvalidNvIndex)",
    "fence-wrong-authorization": "fence-rejected-1|State(TpmResponse(2466))",
    "fence-legacy-reader": "State(InvalidNvIndex)",
    "fence-other-guard": "fence-held|success",
}
CASES = {**GUARD_CASES, **HANDOFF_CASES, **IMAGE_CASES, **FENCE_CASES}
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def observed_result(raw, expected):
    text = ANSI.sub("", raw.decode("utf-8", errors="replace"))
    if expected.startswith("fence-"):
        return observed_fence_result(raw, text, expected)
    def marker(message):
        return re.search(r"^" + re.escape(message) + r"\r?\n", text, re.MULTILINE)
    if expected.startswith("handoff-"):
        return observed_handoff_result(text, expected)
    if expected == "direct-child-rejected":
        # A deliberately admitted child can execute without its guard. Its own
        # snapshot-origin check rejects; db membership supplies no call order.
        if "KNYTOS_BOOT_GUARD" in text or "KNYTOS_BOOT_SENTINEL entered" in text or "snapshot verified" in text or "panicked" in text or "PANIC" in text or "Kernel panic:" in text:
            raise RuntimeError("direct-child control has unexpected authority or execution")
        return bool(marker("KNYTOS_BOOT_SENTINEL rejected SECURITY_VIOLATION"))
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


def observed_fence_result(raw, text, expected):
    phase, base = expected.split("|", 1)
    held = re.search(r"^KNYTOS_BOOT_GUARD fence acquired\r?\n", text, re.MULTILINE)
    pcr = re.search(r"^KNYTOS_BOOT_GUARD pcr4=([0-9a-f]{64}) pcr7=([0-9a-f]{64}) update=([0-9]+)\r?\n", text, re.MULTILINE)
    if phase.startswith("fence-rejected-") and (held or "KNYTOS_BOOT_GUARD pcr4=" in text):
        raise RuntimeError("rejected acquisition reached fenced observation")
    complete = observed_result(raw, base)
    if not complete:
        return False
    if phase.startswith("fence-rejected-"):
        attempted = phase.removeprefix("fence-rejected-")
        return bool(re.search(r"^KNYTOS_BOOT_GUARD fence rejected attempted=" + attempted + r"\r?\n", text, re.MULTILINE))
    reached = re.search(r"^KNYTOS_BOOT_GUARD (selected policy=7|rejected State\(MalformedRecord\))\r?\n", text, re.MULTILINE)
    if not held or not pcr or not reached or not held.start() < pcr.start() < reached.start():
        raise RuntimeError("fenced result lacks ordered complete acquisition and PCR observation")
    return True


def observed_handoff_result(text, expected):
    def line(message):
        return re.search(r"^(?:\[\+\s+[0-9]+\.[0-9]+\] )?" + re.escape(message) + r"\r?\n", text, re.MULTILINE)
    selected_guard = line("KNYTOS_BOOT_GUARD selected policy=7")
    if "KNYTOS_BOOT_GUARD rejected " in text or "KNYTOS_BOOT_SENTINEL entered" in text:
        raise RuntimeError("handoff never reached the kernel verifier")
    authority = "[boot trust] artifact authority selected before platform services"
    published = "[boot trust] admission policy published: revision=7"
    if expected.startswith("handoff-reject-"):
        if authority in text or "[boot trust] admission policy published:" in text or "[node] name service started" in text:
            raise RuntimeError("rejected handoff selected or published authority")
        if "Kernel panic:" not in text:
            return False
        reason = expected.removeprefix("handoff-reject-")
        rejection = line("[boot handoff fixture] " + reason)
        if not selected_guard:
            raise RuntimeError("handoff panic lacks guard selection")
        if not rejection:
            # Do not classify a partial panic line, and reject complete panics
            # whose diagnostic belongs to a different operation.
            if re.search(r"^\[boot handoff fixture\].*\n", text, re.MULTILINE) or "[boot handoff fixture]" not in text:
                raise RuntimeError("handoff panic has an unrelated cause")
            return False
        if selected_guard.start() >= rejection.start():
            raise RuntimeError("handoff rejection preceded parent selection")
        return True
    if "Kernel panic:" in text or "PANIC" in text or "panicked" in text:
        raise RuntimeError("positive handoff panicked")
    present = expected.removeprefix("handoff-success-")
    locked = re.search(r"^(?:\[\+\s+[0-9]+\.[0-9]+\] )?\[boot handoff fixture\] TPM locked snapshot counter=2 PCR-update=[0-9]+\r?\n",text,re.MULTILINE)
    markers = ["[boot handoff fixture] selected installed revision=1 policy=7 management=" + present,
               authority, "[boot handoff fixture] management resource consumed: present=" + present, published,
               "[boot handoff fixture] installation identity controls passed"]
    if present == "true":
        markers.insert(2, "[boot handoff fixture] profile publication rejection retained owner")
    matches = [line(marker) for marker in markers]
    if not all(matches):
        if matches[-1]:
            raise RuntimeError("handoff publication lacks complete prerequisites")
        return False
    positions = [match.start() for match in matches]
    if not selected_guard or not locked or positions != sorted(positions) or not selected_guard.start() < locked.start() < positions[0]:
        raise RuntimeError("handoff authority ordering is invalid")
    return True


def run(command, *, timeout=120, cwd=ROOT, log=None):
    result = subprocess.run([str(x) for x in command], cwd=cwd, capture_output=True, timeout=timeout)
    if log is not None:
        with log.open("ab") as stream:
            stream.write(result.stdout + result.stderr)
    result.check_returncode()
    return result.stdout


def distinct_pe(source, destination):
    # Change a covered COFF header field, without changing application behavior.
    # Signing below recomputes the checksum and creates a valid signature.
    data = bytearray(source.read_bytes())
    offset = int.from_bytes(data[60:64], "little")
    if data[:2] != b"MZ" or data[offset:offset + 4] != b"PE\0\0" or offset + 12 > len(data):
        raise ValueError("unexpected fixture PE header")
    data[offset + 8] ^= 1
    destination.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kernel", type=Path, required=True, help="kernel input; handoff cases require the boot_handoff_test fixture")
    parser.add_argument("--management-resources", type=Path, help="private generated handoff resource directory")
    parser.add_argument("--tools-dir", type=Path, default=ROOT / "target/secure-boot-tools")
    parser.add_argument("--openssl", default="openssl")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--cases", default=",".join(GUARD_CASES))
    parser.add_argument("--retired-guard", type=Path, help="unsigned historical guard for explicit image/certificate retirement controls")
    args = parser.parse_args()
    cases = args.cases.split(",")
    if not cases or len(set(cases)) != len(cases) or set(cases) - CASES.keys():
        parser.error("cases must be unique known names")
    if any(name in HANDOFF_CASES for name in cases) and args.management_resources is None:
        parser.error("handoff cases require --management-resources")
    if any(name.endswith("retired-guard") for name in cases) and args.retired_guard is None:
        parser.error("retirement controls require --retired-guard")
    if any(name in FENCE_CASES for name in cases) and any(name in IMAGE_CASES for name in cases):
        parser.error("fence and image-policy campaigns use independent explicit firmware profiles")
    if not 1 <= args.timeout <= 300:
        parser.error("timeout must be between 1 and 300 seconds")
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {"passed": False, "scope": "native x86 UEFI TCG2 with captured FAT16 boot volume and consuming child; optional Limine kernel entry compatibility only; public fixtures, no production authority or custody", "cases": cases}
    if any(name in HANDOFF_CASES for name in cases):
        result["scope"] = "public x86 guard/TPM/captured volume to one-shot kernel authority and management preparation; no production enrollment, custody, verifier rollback or network TLS qualification"
    if any(name in IMAGE_CASES for name in cases):
        result["scope"] = "disposable x86 firmware authorization of selected Authenticode image identities; certificate controls; no production variable rollback protection or recipient custody"
    if any(name in FENCE_CASES for name in cases):
        result["scope"] = "native x86 one-shot NV write fence, firmware PCR observations and captured selection; no recipient release or production TPM/hierarchy qualification"
    source_paths = ["Cargo.toml", "Cargo.lock", "tools/cluster-sign/rust-toolchain.toml", "rust-toolchain.toml", "tools/boot-guard/Cargo.toml", "scripts/secure-boot-test-requirements.txt", "scripts/tests/test-boot-guard-results.py", "docker/boot-guard-test/Dockerfile", "scripts/run-boot-guard-test.py", "scripts/boot-guard-test-worker.py", "scripts/run-secure-boot-test.py", "crates/knytos-launch/src/trust/installation.rs", "crates/knytos-launch/src/trust/installation/nv.rs", "crates/knytos-launch/src/trust/installation/tpm2.rs", "crates/knytos-launch/examples/generate_boot_guard_fixture.rs"]
    source_paths += ["scripts/boot-image-policy.py", "scripts/build-retired-boot-guard.py", "scripts/tests/test-boot-image-policy.py"]
    source_paths += ["crates/knytos-launch/examples/support/recipient.rs"]
    source_paths += ["crates/knytos-launch/src/trust/installation/tpm2/fence.rs", "crates/knytos-launch/tests/installation_fence.rs"]
    source_paths += ["crates/knytos-launch/src/trust/installation/tpm2/crb.rs", "crates/knytos-launch/tests/installation_crb.rs"]
    source_paths += ["crates/knytos-launch/src/trust/installation/tpm2/mmio.rs", "crates/knytos-launch/src/trust/installation/tpm2/fifo.rs", "crates/knytos-launch/src/trust/installation/tpm2/fifo/fdt.rs"]
    source_paths += [str(p.relative_to(ROOT)) for p in sorted((ROOT / "tools/boot-guard").rglob("*.rs"))]
    result["sources_sha256"] = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in source_paths}
    result["guest_timeout_seconds"] = args.timeout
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
                if any(name in FENCE_CASES or name in HANDOFF_CASES for name in cases):
                    run(["cargo", "+nightly-2026-11-14", "build", "--locked", "--offline", "--manifest-path", ROOT / "tools/boot-guard/Cargo.toml", "--target", "x86_64-unknown-uefi", "--features", "fenced-fixture"], timeout=300, cwd="/private/tmp" if Path("/private/tmp").exists() else "/tmp", log=preparation)
                    sign(binaries / "knytos-boot-guard.efi", fixture / "fenced-guard.efi")
                    distinct_pe(binaries / "knytos-boot-guard.efi", private / "other-fenced.efi")
                    sign(private / "other-fenced.efi", fixture / "other-fenced.efi")
                if any(name in IMAGE_CASES for name in cases):
                    spec = importlib.util.spec_from_file_location("image_policy", ROOT / "scripts/boot-image-policy.py")
                    image_policy = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(image_policy)
                    identities = {}
                    for name in ("guard", "loader"):
                        report = run([signer, "verify", "-CAfile", certificates["db"][1], "-in", fixture / (name + ".efi")], log=preparation)
                        identities[name] = image_policy.verified_image_digest(report)
                    image_policy.enroll(run, args.tools_dir / "venv/bin/virt-fw-vars", variables, fixture / "image-vars.fd", output, list(identities.values()), preparation)
                    result["image_policy"] = {"authenticode_sha256": identities, "certificate_authority_in_db": False}
                    for name, binary in (("guard", "knytos-boot-guard"), ("child", "knytos-boot-sentinel")):
                        changed = private / ("other-" + name + ".efi")
                        distinct_pe(binaries / (binary + ".efi"), changed)
                        sign(changed, fixture / ("other-" + name + ".efi"))
                        report = run([signer, "verify", "-CAfile", certificates["db"][1], "-in", fixture / ("other-" + name + ".efi")], log=preparation)
                        identity = image_policy.verified_image_digest(report)
                        if identity in identities.values():
                            raise ValueError("alternate fixture must have a distinct image identity")
                        result["image_policy"]["other_" + name] = identity
                    sign(binaries / "knytos-boot-sentinel.efi", fixture / "foreign-child.efi", "foreign")
                    if args.retired_guard is not None:
                        result["retired_guard_sha256"] = hashlib.sha256(args.retired_guard.read_bytes()).hexdigest()
                        sign(args.retired_guard, fixture / "retired-guard.efi")
                        report = run([signer, "verify", "-CAfile", certificates["db"][1], "-in", fixture / "retired-guard.efi"], log=preparation)
                        identity = image_policy.verified_image_digest(report)
                        if identity in identities.values():
                            raise ValueError("retired guard is still authorized by image policy")
                        result["image_policy"]["retired_guard"] = identity
                (fixture / "config").write_bytes(b"public fixture configuration\n")
                (fixture / "management").write_bytes(b"public fixture management resource\n")
                (fixture / "kernel").write_bytes(args.kernel.read_bytes())
                (fixture / "return-config").write_bytes(b"return-to-guard\n")
                selections = [("selection", "loader.efi", "config", "management"), ("unsigned-selection", "unsigned-child.efi", "config", "management"), ("return-selection", "loader.efi", "return-config", "management"), ("absent-selection", "loader.efi", "config", "-")]
                if any(name in IMAGE_CASES for name in cases):
                    selections += [("other-child-selection", "other-child.efi", "config", "management"), ("foreign-child-selection", "foreign-child.efi", "config", "management")]
                if "limine-device" in cases or any(name in HANDOFF_CASES for name in cases):
                    run([ROOT / "scripts/verify-limine.sh"], log=preparation)
                    sign(ROOT / "limine-binary/BOOTX64.EFI", fixture / "limine.efi")
                    kernel_hash = hashlib.blake2b((fixture / "kernel").read_bytes()).hexdigest()
                    (fixture / "limine-config").write_text("TIMEOUT: 0\nSERIAL: yes\nHASH_MISMATCH_PANIC: yes\nEDITOR_ENABLED: no\n/Knytos captured volume compatibility\n PROTOCOL: limine\n KERNEL_PATH: boot():/KERNEL.ELF#" + kernel_hash + "\n KASLR: no\n")
                    selections.append(("limine-selection", "limine.efi", "limine-config", "management"))
                for name in cases:
                    if name not in HANDOFF_CASES:
                        continue
                    config = "TIMEOUT: 0\nSERIAL: yes\nHASH_MISMATCH_PANIC: yes\nEDITOR_ENABLED: no\n/Knytos captured installation handoff\n PROTOCOL: limine\n KERNEL_PATH: boot():/KERNEL.ELF#" + kernel_hash + "\n KASLR: no\n"
                    modules = [("INSTALL.BIN", "knytos.installation"), ("LOADER.EFI", "knytos.loader"), ("limine.conf", "knytos.configuration")]
                    if name == "handoff-missing-record": modules = modules[1:]
                    if name == "handoff-duplicate-config": modules.append(modules[-1])
                    if name == "handoff-unknown": modules[1] = ("LOADER.EFI", "knytos.unknown")
                    if name == "handoff-record-size": modules[0] = ("POLICY.BIN", "knytos.installation")
                    if name == "handoff-tpm-record": modules[0] = ("limine.conf", "knytos.installation")
                    management = "-"
                    if name not in ("handoff-absent", "handoff-duplicate-config", "handoff-tpm-record"):
                        resource = {"handoff-management-signature": "signature.bin", "handoff-management-policy": "wrong-policy.bin"}.get(name, "good.bin")
                        management = name + ".management"
                        (fixture / management).write_bytes((args.management_resources / resource).read_bytes())
                        if name != "handoff-management-missing": modules.append(("MANAGE.BIN", "knytos.management"))
                    for path, tag in modules:
                        config += " MODULE_PATH: boot():/" + path + "\n MODULE_STRING: " + tag + "\n"
                    if name == "handoff-tpm-record":
                        # A correctly sized ordinary module must not replace the
                        # independently read installed TPM record. Use captured
                        # config bytes, padded with a harmless Limine comment.
                        padding = 512 - len(config.encode()) - 2
                        if padding < 0: raise ValueError("record mismatch control exceeds 512 bytes")
                        config += "#" + "x" * padding + "\n"
                    config_name = name + ".conf"
                    (fixture / config_name).write_text(config)
                    selections.append((name, "limine.efi", config_name, management))
                for name, loader, config, management in selections:
                    run(["cargo", f"+{HOST_TOOLCHAIN}", "run", "--locked", "--offline", "--manifest-path", ROOT / "crates/knytos-launch/Cargo.toml", "--example", "generate_boot_guard_fixture", "--", fixture / name, fixture / loader, fixture / config, fixture / "kernel", "-" if management == "-" else fixture / management], timeout=300, cwd="/private/tmp" if Path("/private/tmp").exists() else "/tmp", log=preparation)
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
                if "fence-valid" in cases and "fence-other-guard" in cases:
                    values = {}
                    for name in ("fence-valid", "fence-other-guard"):
                        text = (output / (name + ".serial.log")).read_text()
                        match = re.search(r"^KNYTOS_BOOT_GUARD pcr4=([0-9a-f]{64}) pcr7=([0-9a-f]{64}) update=([0-9]+)$", text, re.MULTILINE)
                        if match is None:
                            raise RuntimeError("missing complete firmware PCR capture")
                        values[name] = {"pcr4": match[1], "pcr7": match[2], "update_counter": int(match[3])}
                    if values["fence-valid"]["pcr4"] == values["fence-other-guard"]["pcr4"] or values["fence-valid"]["pcr7"] != values["fence-other-guard"]["pcr7"]:
                        raise RuntimeError("image measurement control did not isolate PCR4 from unchanged firmware policy")
                    result["firmware_pcr_control"] = values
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
