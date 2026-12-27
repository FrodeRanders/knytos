#!/usr/bin/env python3
"""Disposable host TPM policy/fence qualification, without native boot claims."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import subprocess
import time

FIXTURE = Path("/fixture")
WORK = Path("/tmp/recipient-private")
EVIDENCE = Path("/tmp/evidence")
INDICES = ("0x1500040", "0x1500041", "0x1500042")
OPERAND_BYTES = 32
RELEASE_CASES = ("complete-policy-release", "empty-password-rejected", "incomplete-policy-rejected",
                 "wrong-counter", "same-policy-different-management", "wrong-nv-authorization",
                 "fenced-counter-increment-rejected", "fenced-both-slot-writes-rejected",
                 "release-after-rejected-writes", "pcr-change-after-policy-rejected-at-use",
                 "changed-entry-measurement-rejected")


def record_operands(record):
    if len(record) != 512:
        raise ValueError("installation record must contain exactly 512 bytes")
    return [(8 + offset, record[offset:offset + OPERAND_BYTES]) for offset in range(0, len(record), OPERAND_BYTES)]


def require_tpm_rejection(completed, expected_error):
    codes = re.findall(rb"\(0x([0-9A-Fa-f]+)\)", completed.stderr)
    if completed.returncode == 0 or b"Received TPM Error" not in completed.stderr or int(expected_error, 16) not in [int(code, 16) for code in codes]:
        raise RuntimeError("expected exact TPM rejection " + expected_error)


def main():
    WORK.mkdir(mode=0o700)
    EVIDENCE.mkdir()
    result = {"passed": False, "scope": "host-injected PCR values, boot-time NV write locks and real TPM sealed recipient; no native chain/custody qualification", "results": []}
    tpm = None
    log = EVIDENCE / "commands.log"
    def command(*args, expected_error=None):
        completed = subprocess.run([str(x) for x in args], cwd=WORK, capture_output=True, timeout=30)
        with log.open("ab") as stream:
            stream.write(("$ " + " ".join(str(x) for x in args) + "\n").encode())
            stream.write(completed.stdout + completed.stderr)
        if expected_error is None:
            completed.check_returncode()
        else:
            require_tpm_rejection(completed, expected_error)
        return completed.stdout
    def passed(name):
        result["results"].append({"case": name, "passed": True})
        print("PASS", name, flush=True)
    def session(name, *, trial=False):
        path = WORK / (name + ".session")
        args = ["tpm2_startauthsession", "-S", path]
        if not trial:
            args += ["--policy-session"]
        command(*args)
        return path
    def pcr(path, expected="pcr.expected", error=None):
        command("tpm2_policypcr", "-S", path, "-l", "sha256:4,7", "-f", WORK / expected, expected_error=error)
    def nv(path, index, operand, *, offset=0, auth="nv.auth", error=None):
        if not 1 <= (WORK / operand).stat().st_size <= OPERAND_BYTES:
            raise ValueError("TPM policy operand exceeds the qualified bound")
        command("tpm2_policynv", "-S", path, "-P", "file:" + str(WORK / auth), "-i", WORK / operand, "--offset", offset, index, "eq", expected_error=error)
    def policy(path, output=None):
        pcr(path)
        nv(path, INDICES[0], "counter.expected")
        for offset, _ in record_operands((WORK / "record.expected").read_bytes()):
            nv(path, INDICES[1], "record-" + str(offset), offset=offset)
        args = ["tpm2_policycommandcode", "-S", path]
        if output is not None:
            args += ["-L", output]
        command(*args, "TPM2_CC_Unseal")
    def unseal(name, path=None, error=None):
        destination = WORK / (name + ".released")
        args = ["tpm2_unseal", "-c", WORK / "recipient.ctx", "-o", destination]
        if path is not None:
            args += ["-p", "session:" + str(path)]
        command(*args, expected_error=error)
        if error is not None:
            if destination.exists() and destination.stat().st_size:
                raise RuntimeError("rejected release wrote private material")
        elif not hmac.compare_digest(destination.read_bytes(), (FIXTURE / "recipient.key").read_bytes()):
            raise RuntimeError("released recipient differs from enrollment")
        command("tpm2_flushcontext", "-t")
        return destination
    try:
        state = WORK / "state"
        state.mkdir(mode=0o700)
        socket = str(WORK / "tpm.sock")
        os.environ["TPM2TOOLS_TCTI"] = "swtpm:path=" + socket
        with (EVIDENCE / "tpm.log").open("wb") as errors:
            tpm = subprocess.Popen(["swtpm", "socket", "--tpm2", "--tpmstate", f"dir={state}", "--server", f"type=unixio,path={socket}", "--ctrl", f"type=unixio,path={socket}.ctrl", "--flags", "not-need-init,startup-clear"], stdout=errors, stderr=errors)
        # Bounded readiness probe only; mutations are never retried.
        deadline = time.monotonic() + 10
        while True:
            ready = subprocess.run(["tpm2_getcap", "properties-fixed"], capture_output=True, timeout=2)
            if ready.returncode == 0:
                break
            if tpm.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("TPM startup deadline")
            time.sleep(0.1)
        for name in ("owner.auth", "nv.auth", "wrong.auth"):
            path = WORK / name
            path.write_bytes(os.urandom(32))
            path.chmod(0o600)
        command("tpm2_changeauth", "-c", "owner", "file:" + str(WORK / "owner.auth"))
        for index, size, attributes, contents in (
            (INDICES[0], 8, "authread|authwrite|nt=counter|no_da|write_stclear", None),
            (INDICES[1], 552, "authread|authwrite|writeall|no_da|write_stclear", FIXTURE / "selection/slot0.bin"),
            (INDICES[2], 552, "authread|authwrite|writeall|no_da|write_stclear", FIXTURE / "selection/slot1.bin"),
        ):
            command("tpm2_nvdefine", "-C", "o", "-P", "file:" + str(WORK / "owner.auth"), "-p", "file:" + str(WORK / "nv.auth"), "-s", size, "-a", attributes, index)
            if contents is not None:
                command("tpm2_nvwrite", "-P", "file:" + str(WORK / "nv.auth"), "-i", contents, index)
        for _ in range(2):
            command("tpm2_nvincrement", "-P", "file:" + str(WORK / "nv.auth"), INDICES[0])
        command("tpm2_nvread", "-P", "file:" + str(WORK / "nv.auth"), "-s", 8, "-o", WORK / "counter.actual", INDICES[0])
        if (WORK / "counter.actual").read_bytes() != (2).to_bytes(8, "big"):
            raise RuntimeError("unexpected initialized counter")
        # Lock every participating index once; then independently read back the
        # complete selected state. Any error terminates this enrollment owner.
        for index in INDICES:
            command("tpm2_nvwritelock", "-P", "file:" + str(WORK / "nv.auth"), index)
        command("tpm2_nvread", "-P", "file:" + str(WORK / "nv.auth"), "-s", 8, "-o", WORK / "counter.actual", INDICES[0])
        if (WORK / "counter.actual").read_bytes() != (2).to_bytes(8, "big"):
            raise RuntimeError("counter changed before fence")
        command("tpm2_nvread", "-P", "file:" + str(WORK / "nv.auth"), "-s", 552, "-o", WORK / "slot.actual", INDICES[1])
        if (WORK / "slot.actual").read_bytes() != (FIXTURE / "selection/slot0.bin").read_bytes():
            raise RuntimeError("selected slot changed before fence")
        metadata = command("tpm2_nvreadpublic")
        (EVIDENCE / "nv-public.txt").write_bytes(metadata)
        if metadata.count(b"writelocked") != 3:
            raise RuntimeError("missing complete NV write fence")
        (WORK / "counter.expected").write_bytes((2).to_bytes(8, "big"))
        (WORK / "record.expected").write_bytes((FIXTURE / "selection/installation.bin").read_bytes())
        for offset, value in record_operands((WORK / "record.expected").read_bytes()):
            (WORK / ("record-" + str(offset))).write_bytes(value)
        (WORK / "counter.wrong").write_bytes((3).to_bytes(8, "big"))
        wrong = bytearray((WORK / "record.expected").read_bytes())
        wrong[480] ^= 1
        (WORK / "record.wrong").write_bytes(wrong[480:512])
        # Synthetic measurements deliberately do not claim firmware event origin.
        for number, label in ((4, b"Knytos fixture guard then child"), (7, b"Knytos fixture enrolled firmware policy")):
            command("tpm2_pcrextend", f"{number}:sha256=" + hashlib.sha256(label).hexdigest())
        command("tpm2_pcrread", "-o", WORK / "pcr.expected", "sha256:4,7")
        (EVIDENCE / "pcr.expected").write_bytes((WORK / "pcr.expected").read_bytes())
        trial = session("trial", trial=True)
        policy(trial, WORK / "release.policy")
        command("tpm2_flushcontext", trial)
        (EVIDENCE / "release.policy").write_bytes((WORK / "release.policy").read_bytes())
        command("tpm2_createprimary", "-C", "o", "-P", "file:" + str(WORK / "owner.auth"), "-c", WORK / "primary.ctx")
        command("tpm2_flushcontext", "-t")
        command("tpm2_create", "-C", WORK / "primary.ctx", "-i", FIXTURE / "recipient.key", "-L", WORK / "release.policy", "-a", "fixedtpm|fixedparent", "-u", WORK / "recipient.pub", "-r", WORK / "recipient.priv")
        command("tpm2_flushcontext", "-t")
        command("tpm2_load", "-C", WORK / "primary.ctx", "-u", WORK / "recipient.pub", "-r", WORK / "recipient.priv", "-c", WORK / "recipient.ctx")
        command("tpm2_readpublic", "-c", WORK / "recipient.ctx", "-o", EVIDENCE / "recipient.pub")
        command("tpm2_flushcontext", "-t")
        complete = session("valid")
        policy(complete)
        released = unseal("valid", complete)
        command("tpm2_flushcontext", complete)
        passed("complete-policy-release")
        (WORK / "released.key").write_bytes(released.read_bytes())
        unseal("password", error="12f")
        passed("empty-password-rejected")
        incomplete = session("incomplete")
        pcr(incomplete)
        unseal("incomplete", incomplete, "99d")
        command("tpm2_flushcontext", incomplete)
        passed("incomplete-policy-rejected")
        for name, operand, index, auth, offset, error in (
            ("wrong-counter", "counter.wrong", INDICES[0], "nv.auth", 0, "126"),
            ("same-policy-different-management", "record.wrong", INDICES[1], "nv.auth", 488, "126"),
            ("wrong-nv-authorization", "counter.expected", INDICES[0], "wrong.auth", 0, "9a2"),
        ):
            pending = session(name)
            pcr(pending)
            nv(pending, index, operand, auth=auth, offset=offset, error=error)
            command("tpm2_flushcontext", pending)
            passed(name)
        pending = session("late-write")
        policy(pending)
        command("tpm2_nvincrement", "-P", "file:" + str(WORK / "nv.auth"), INDICES[0], expected_error="148")
        passed("fenced-counter-increment-rejected")
        for index in INDICES[1:]:
            command("tpm2_nvwrite", "-P", "file:" + str(WORK / "nv.auth"), "-i", FIXTURE / "selection/slot1.bin", index, expected_error="148")
        passed("fenced-both-slot-writes-rejected")
        unseal("after-rejected-writes", pending)
        command("tpm2_flushcontext", pending)
        passed("release-after-rejected-writes")
        pending = session("late-pcr")
        policy(pending)
        command("tpm2_pcrextend", "4:sha256=" + hashlib.sha256(b"different entry sequence").hexdigest())
        unseal("late-pcr", pending, "128")
        command("tpm2_flushcontext", pending)
        passed("pcr-change-after-policy-rejected-at-use")
        stale = session("stale-pcr")
        pcr(stale, error="1c4")
        command("tpm2_flushcontext", stale)
        passed("changed-entry-measurement-rejected")
        (EVIDENCE / "packages.txt").write_bytes(command("dpkg-query", "-W", "swtpm", "libtpms0", "tpm2-tools"))
        if tuple(item["case"] for item in result["results"]) != RELEASE_CASES:
            raise RuntimeError("incomplete release controls")
        result["passed"] = True
    except BaseException as error:
        result["error"] = type(error).__name__ + ": " + str(error)
        raise
    finally:
        if tpm is not None:
            tpm.terminate()
            try:
                tpm.wait(timeout=10)
            except subprocess.TimeoutExpired:
                tpm.kill()
                tpm.wait()
        (EVIDENCE / "results.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
