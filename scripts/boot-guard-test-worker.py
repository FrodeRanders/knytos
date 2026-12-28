#!/usr/bin/env python3
"""Container-side owner of disposable swtpm and UEFI QEMU processes."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

spec = importlib.util.spec_from_file_location("guard_test", Path(__file__).with_name("run-boot-guard-test.py"))
guard_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard_test)
FIXTURE = Path("/fixture")
OUTPUT = Path("/tmp/evidence")
OUTPUT.mkdir()


def stop(child):
    if child.poll() is None:
        child.terminate()
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()


def case(name, timeout):
    work = Path("/tmp") / ("case-" + name)
    work.mkdir(mode=0o700)
    log = OUTPUT / (name + ".preparation.log")
    def run(*command, data=None):
        result = subprocess.run([str(x) for x in command], input=data, capture_output=True, check=False, timeout=30, cwd=work)
        with log.open("ab") as stream:
            stream.write(result.stdout + result.stderr)
        result.check_returncode()
        return result.stdout
    state = work / "state"
    state.mkdir()
    socket = str(work / "tpm.sock")
    tpm_command = ["swtpm", "socket", "--tpm2", "--tpmstate", f"dir={state}", "--ctrl", f"type=unixio,path={socket}.ctrl", "--flags", "not-need-init"]
    os.environ["TPM2TOOLS_TCTI"] = "swtpm:path=" + socket
    with (OUTPUT / (name + ".tpm.log")).open("wb") as errors:
        tpm = subprocess.Popen(tpm_command + ["--server", f"type=unixio,path={socket}", "--flags", "not-need-init,startup-clear"], stdout=errors, stderr=errors)
        try:
            # This bounded probe waits for process/socket startup only. No TPM
            # mutation is replayed after acceptance or uncertain completion.
            deadline = time.monotonic() + 10
            while True:
                ready = subprocess.run(["tpm2_getcap", "properties-fixed"], capture_output=True, timeout=2)
                if ready.returncode == 0:
                    break
                if tpm.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("software TPM startup deadline")
                time.sleep(0.1)
            auth = work / "auth"
            auth.write_bytes(bytes([56 if name in ("wrong-authorization", "fence-wrong-authorization") else 55]) * 32)
            auth.chmod(0o600)
            owner = "file:/fixture/owner.auth"
            authorization = "file:" + str(auth)
            run("tpm2_changeauth", "-c", "owner", owner)
            selection = FIXTURE / (name if name in guard_test.HANDOFF_CASES else {"fence-unsigned-child": "unsigned-selection", "fence-returning-child": "return-selection", "image-unsigned-child": "unsigned-selection", "image-other-child": "other-child-selection", "certificate-other-child": "other-child-selection", "image-foreign-child": "foreign-child-selection", "unsigned-child": "unsigned-selection", "returning-child": "return-selection", "valid-no-management": "absent-selection", "limine-device": "limine-selection"}.get(name, "selection"))
            slot = bytearray((selection / "slot0.bin").read_bytes())
            if name in ("corrupt-record", "fence-corrupt-record", "policy-signature"):
                slot[8 if name != "policy-signature" else 8 + 375] ^= 1
                slot[520:] = hashlib.sha256(slot[:520]).digest()
            (work / "slot").write_bytes(slot)
            for index, size, attributes, contents in [
                ("0x1500040", 8, "authread|authwrite|nt=counter|no_da", None),
                ("0x1500041", 552, "authread|authwrite|writeall|no_da", work / "slot"),
                ("0x1500042", 552, "authread|authwrite|writeall|no_da", selection / "slot1.bin"),
            ]:
                if name in guard_test.FENCE_CASES and name != "fence-unfenced-media":
                    attributes += "|write_stclear"
                if name in guard_test.HANDOFF_CASES and name != "handoff-tpm-unlocked":
                    attributes += "|write_stclear"
                if name == "fence-wrong-attributes" and index == "0x1500041":
                    attributes = "authread|authwrite|no_da|write_stclear"
                if name == "missing-index" and index == "0x1500042":
                    continue
                if name == "wrong-attributes" and index == "0x1500041":
                    attributes = "authread|authwrite|no_da"
                run("tpm2_nvdefine", "-C", "o", "-P", owner, "-p", authorization, "-s", size, "-a", attributes, index)
                if contents:
                    run("tpm2_nvwrite", "-P", authorization, "-i", contents, index)
            run("tpm2_nvincrement", "-P", authorization, "0x1500040")
            initial = run("tpm2_nvread", "-P", authorization, "-s", 8, "0x1500040")
            if int.from_bytes(initial, "big") != 1:
                raise RuntimeError("unexpected fresh counter")
            run("tpm2_nvincrement", "-P", authorization, "0x1500040")
            if name == "counter-ahead":
                run("tpm2_nvincrement", "-P", authorization, "0x1500040")
            (OUTPUT / (name + ".nv-public.txt")).write_bytes(run("tpm2_nvreadpublic"))
            run("tpm2_shutdown", "-c")
        finally:
            stop(tpm)
    for path in (Path(socket), Path(socket + ".ctrl")):
        path.unlink(missing_ok=True)
    media = work / "media.img"
    with media.open("wb") as stream:
        stream.truncate(128 * 1024 * 1024)
    run("mkfs.vfat", media)
    run("mmd", "-i", media, "::/EFI", "::/EFI/BOOT", "::/knytos")
    guard = {"image-direct-child": "loader.efi", "image-unsigned-current": "unsigned-guard.efi", "image-foreign-current": "foreign.efi", "image-other-guard": "other-guard.efi", "certificate-other-guard": "other-guard.efi", "image-retired-guard": "retired-guard.efi", "certificate-retired-guard": "retired-guard.efi", "unsigned-guard": "unsigned-guard.efi", "foreign-guard": "foreign.efi"}.get(name, "guard.efi")
    if name in guard_test.FENCE_CASES and name != "fence-legacy-reader":
        guard = "other-fenced.efi" if name == "fence-other-guard" else "fenced-guard.efi"
    if name in guard_test.HANDOFF_CASES and name != "handoff-tpm-unlocked":
        guard = "fenced-guard.efi"
    run("mcopy", "-i", media, FIXTURE / guard, "::/EFI/BOOT/BOOTX64.EFI")
    files = {"loader": ("unsigned-child.efi" if name in ("unsigned-child", "fence-unsigned-child") else "loader.efi", "LOADER.EFI"), "config": ("config", "limine.conf"), "kernel": ("kernel", "kernel.elf"), "management": ("management", "management.bin")}
    if name in ("image-other-child", "certificate-other-child", "image-unsigned-child", "image-foreign-child"):
        files["loader"] = ({"image-unsigned-child": "unsigned-child.efi", "image-foreign-child": "foreign-child.efi"}.get(name, "other-child.efi"), "LOADER.EFI")
    if name in ("returning-child", "fence-returning-child"):
        files["config"] = ("return-config", "limine.conf")
    if name == "limine-device":
        files["config"] = ("limine-config", "limine.conf")
        files["loader"] = ("limine.efi", "LOADER.EFI")
    if name in guard_test.HANDOFF_CASES:
        files["config"] = (name + ".conf", "limine.conf")
        files["loader"] = ("limine.efi", "LOADER.EFI")
        files["management"] = (name + ".management", "management.bin")
    for key, (source, destination) in files.items():
        if name in ("management-missing", "valid-no-management", "handoff-absent", "handoff-duplicate-config", "handoff-tpm-record") and key == "management":
            continue
        data = (FIXTURE / source).read_bytes()
        if name == key + "-tamper":
            data = data[:-1] + bytes([data[-1] ^ 1])
        path = work / destination
        path.write_bytes(data)
        run("mcopy", "-i", media, path, "::/knytos/" + destination)
    variables = work / "vars.fd"
    shutil.copyfile(FIXTURE / ("image-vars.fd" if name.startswith("image-") else "vars.fd"), variables)
    serial = OUTPUT / (name + ".serial.log")
    command = ["qemu-system-x86_64", "-machine", "q35,smm=on", "-cpu", "max", "-m", "512M", "-global", "driver=cfi.pflash01,property=secure,value=on", "-drive", "if=pflash,format=raw,unit=0,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd,readonly=on", "-drive", f"if=pflash,format=raw,unit=1,file={variables}", "-drive", f"if=none,file={media},format=raw,id=esp,readonly=on", "-device", "qemu-xhci,id=xhci", "-device", "usb-storage,bus=xhci.0,drive=esp,bootindex=1", "-display", "none", "-serial", f"file:{serial}", "-monitor", "none", "-nic", "none", "-no-reboot"]
    if name == "limine-device" or name in guard_test.HANDOFF_CASES:
        command += ["-smp", "4"]
        data = work / "data.img"
        with data.open("wb") as stream:
            stream.truncate(512 * 1024 * 1024)
        command += ["-drive", f"if=none,file={data},format=raw,id=data0", "-device", "nvme,drive=data0,serial=guard0", "-device", "intel-iommu"]
    with (OUTPUT / (name + ".tpm.log")).open("ab") as tpm_errors, (OUTPUT / (name + ".qemu.log")).open("wb") as errors:
        tpm = subprocess.Popen(tpm_command, stdout=tpm_errors, stderr=tpm_errors)
        try:
            if name not in ("missing-tpm", "certificate-retired-guard"):
                device="tpm-crb" if name in guard_test.HANDOFF_CASES and name != "handoff-tpm-interface" else "tpm-tis"
                command += ["-chardev", f"socket,id=chrtpm,path={socket}.ctrl", "-tpmdev", "emulator,id=tpm0,chardev=chrtpm", "-device", device+",tpmdev=tpm0"]
                deadline = time.monotonic() + 10
                while not Path(socket + ".ctrl").exists():
                    if tpm.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError("TPM socket startup deadline")
                    time.sleep(0.1)
            child = subprocess.Popen(command, stdout=errors, stderr=errors)
            try:
                deadline = time.monotonic() + timeout
                while True:
                    if serial.exists() and guard_test.observed_result(serial.read_bytes(), guard_test.CASES[name]):
                        break
                    if child.poll() is not None:
                        raise RuntimeError("QEMU exited without expected evidence")
                    if time.monotonic() >= deadline:
                        raise RuntimeError("guest evidence deadline")
                    time.sleep(0.1)
            finally:
                stop(child)
        finally:
            stop(tpm)
    return {"case": name, "evidence": guard_test.CASES[name], "passed": True}


def main():
    summary = {"passed": False, "results": []}
    try:
        for name in sys.argv[1].split(","):
            summary["results"].append(case(name, int(sys.argv[2])))
            print("PASS", name, flush=True)
        summary["passed"] = True
    except BaseException as error:
        summary["error"] = type(error).__name__ + ": " + str(error)
        raise
    finally:
        (OUTPUT / "campaign.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
