#!/usr/bin/env python3
"""Own disposable native capture, trusted provisioning and release boots."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
spec = importlib.util.spec_from_file_location('verdict', '/tmp/boot-release-results.py')
verdict = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verdict)
FIXTURE = Path('/fixture')
PRIVATE = Path('/tmp/release-private')
OUTPUT = Path('/tmp/evidence')
INDICES = ('0x1500040', '0x1500041', '0x1500042')

def run(*command, cwd, log):
    completed = subprocess.run([str(x) for x in command], cwd=cwd, capture_output=True, timeout=30)
    with log.open('ab') as stream:
        stream.write(completed.stdout + completed.stderr)
    completed.check_returncode()
    return completed.stdout

def stop(child):
    if child.poll() is None:
        child.terminate()
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()

def tpm(work, state, *, server):
    socket = str(work / 'tpm.sock')
    for path in (Path(socket), Path(socket + '.ctrl')):
        path.unlink(missing_ok=True)
    args = ['swtpm', 'socket', '--tpm2', '--tpmstate', f'dir={state}', '--ctrl', f'type=unixio,path={socket}.ctrl', '--flags', 'not-need-init']
    if server:
        args += ['--server', f'type=unixio,path={socket}', '--flags', 'not-need-init,startup-clear']
    errors = (OUTPUT / (work.name + '.tpm.log')).open('ab')
    child = subprocess.Popen(args, stdout=errors, stderr=errors)
    errors.close()
    os.environ['TPM2TOOLS_TCTI'] = 'swtpm:path=' + socket
    deadline = time.monotonic() + 10
    try:
        while True:
            if server:
                ready = subprocess.run(['tpm2_getcap', 'properties-fixed'], capture_output=True, timeout=2).returncode == 0
            else:
                ready = Path(socket + '.ctrl').exists()
            if ready:
                return (child, socket)
            if child.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError('TPM startup deadline')
            time.sleep(0.1)
    except BaseException:
        stop(child)
        raise

def boot(name, state, *, enrollment=None, guard='guard.efi', selection='selection'):
    work = PRIVATE / name
    work.mkdir(mode=448)
    log = OUTPUT / (name + '.preparation.log')
    command = lambda *args: run(*args, cwd=work, log=log)
    media = work / 'media.img'
    with media.open('wb') as stream:
        stream.truncate(128 * 1024 * 1024)
    command('mkfs.vfat', media)
    command('mmd', '-i', media, '::/EFI', '::/EFI/BOOT', '::/knytos')
    command('mcopy', '-i', media, FIXTURE / guard, '::/EFI/BOOT/BOOTX64.EFI')
    for source, destination in (('loader.efi', 'LOADER.EFI'), ('config', 'limine.conf'), ('kernel', 'kernel.elf'), ('resources/good.bin' if selection == 'selection' else 'changed-management', 'management.bin')):
        command('mcopy', '-i', media, FIXTURE / source, '::/knytos/' + destination)
    if enrollment:
        command('mcopy', '-i', media, FIXTURE / enrollment, '::/knytos/recipient.bin')
    variables = work / 'vars.fd'
    shutil.copyfile(FIXTURE / 'vars.fd', variables)
    serial = OUTPUT / (name + '.serial.log')
    expected = 'Files(NOT_FOUND)' if name == 'capture' else verdict.CASES[name]
    child_tpm, socket = tpm(work, state, server=False)
    try:
        with (OUTPUT / (name + '.qemu.log')).open('wb') as errors:
            child = subprocess.Popen(['qemu-system-x86_64', '-machine', 'q35,smm=on', '-cpu', 'max', '-m', '512M', '-global', 'driver=cfi.pflash01,property=secure,value=on', '-drive', 'if=pflash,format=raw,unit=0,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd,readonly=on', '-drive', f'if=pflash,format=raw,unit=1,file={variables}', '-drive', f'if=none,file={media},format=raw,id=esp,readonly=on', '-device', 'qemu-xhci,id=xhci', '-device', 'usb-storage,bus=xhci.0,drive=esp,bootindex=1', '-chardev', f'socket,id=chrtpm,path={socket}.ctrl', '-tpmdev', 'emulator,id=tpm0,chardev=chrtpm', '-device', 'tpm-tis,tpmdev=tpm0', '-display', 'none', '-serial', f'file:{serial}', '-monitor', 'none', '-nic', 'none', '-no-reboot'], stdout=errors, stderr=errors)
            try:
                deadline = time.monotonic() + 60
                while True:
                    if serial.exists() and verdict.observed(serial.read_bytes(), expected):
                        break
                    if child.poll() is not None:
                        raise RuntimeError('QEMU exited without expected evidence')
                    if time.monotonic() >= deadline:
                        raise RuntimeError('native recipient evidence deadline')
                    time.sleep(0.1)
            finally:
                stop(child)
    finally:
        stop(child_tpm)
    return {'case': name, 'passed': True, 'evidence': expected}

def capture():
    PRIVATE.mkdir(mode=448)
    OUTPUT.mkdir()
    state = PRIVATE / 'base-state'
    state.mkdir(mode=448)
    work = PRIVATE / 'initialize'
    work.mkdir(mode=448)
    log = OUTPUT / 'initialization.log'
    tool = lambda *args: run(*args, cwd=work, log=log)
    child, _ = tpm(work, state, server=True)
    try:
        owner = 'file:/fixture/owner.auth'
        auth = 'file:/fixture/nv.auth'
        tool('tpm2_changeauth', '-c', 'owner', owner)
        for index, size, attrs, contents in ((INDICES[0], 8, 'authread|authwrite|nt=counter|no_da|write_stclear', None), (INDICES[1], 552, 'authread|authwrite|writeall|no_da|write_stclear', FIXTURE / 'selection/slot0.bin'), (INDICES[2], 552, 'authread|authwrite|writeall|no_da|write_stclear', FIXTURE / 'selection/slot1.bin')):
            tool('tpm2_nvdefine', '-C', 'o', '-P', owner, '-p', auth, '-s', size, '-a', attrs, index)
            if contents:
                tool('tpm2_nvwrite', '-P', auth, '-i', contents, index)
        for _ in range(2):
            tool('tpm2_nvincrement', '-P', auth, INDICES[0])
        tool('tpm2_shutdown', '-c')
    finally:
        stop(child)
    result = boot('capture', state)
    raw = verdict.ANSI.sub('', (OUTPUT / 'capture.serial.log').read_text())
    match = re.search('^' + verdict.PCR + '$', raw, re.MULTILINE)
    if not match:
        raise RuntimeError('no complete approved image PCR capture')
    (OUTPUT / 'pcr.expected').write_bytes(bytes.fromhex(match[1] + match[2]))
    (OUTPUT / 'capture.json').write_text(json.dumps(result, indent=2) + '\n')

def provision():
    work = PRIVATE / 'provision'
    work.mkdir(mode=448)
    log = OUTPUT / 'provision.log'
    tool = lambda *args: run(*args, cwd=work, log=log)
    child, _ = tpm(work, PRIVATE / 'base-state', server=True)
    try:
        owner = 'file:/fixture/owner.auth'
        auth = 'file:/fixture/nv.auth'
        for index in INDICES:
            tool('tpm2_nvwritelock', '-P', auth, index)
        tool('tpm2_startauthsession', '-S', work / 'trial')
        tool('tpm2_policypcr', '-S', work / 'trial', '-l', 'sha256:4,7', '-f', OUTPUT / 'pcr.expected')
        (work / 'counter').write_bytes((2).to_bytes(8, 'big'))
        tool('tpm2_policynv', '-S', work / 'trial', '-P', auth, '-i', work / 'counter', INDICES[0], 'eq')
        record = (FIXTURE / 'selection/installation.bin').read_bytes()
        if len(record) != 512:
            raise RuntimeError('record length')
        for offset in range(0, 512, 32):
            (work / 'operand').write_bytes(record[offset:offset + 32])
            tool('tpm2_policynv', '-S', work / 'trial', '-P', auth, '-i', work / 'operand', '--offset', 8 + offset, INDICES[1], 'eq')
        tool('tpm2_policycommandcode', '-S', work / 'trial', '-L', OUTPUT / 'release.policy', 'TPM2_CC_Unseal')
        tool('tpm2_flushcontext', work / 'trial')
        tool('tpm2_createprimary', '-C', 'o', '-P', owner, '-c', work / 'primary')
        tool('tpm2_flushcontext', '-t')
        tool('tpm2_create', '-C', work / 'primary', '-i', FIXTURE / 'recipient.key', '-L', OUTPUT / 'release.policy', '-a', 'fixedtpm|fixedparent', '-u', work / 'recipient.pub', '-r', work / 'recipient.priv')
        tool('tpm2_flushcontext', '-t')
        tool('tpm2_load', '-C', work / 'primary', '-u', work / 'recipient.pub', '-r', work / 'recipient.priv', '-c', work / 'recipient.ctx')
        tool('tpm2_flushcontext', '-t')
        tool('tpm2_evictcontrol', '-C', 'o', '-P', owner, '-c', work / 'recipient.ctx', '0x81000040')
        tool('tpm2_flushcontext', '-t')
        tool('tpm2_readpublic', '-c', '0x81000040', '-n', OUTPUT / 'recipient.name', '-o', OUTPUT / 'recipient.pub')
        (OUTPUT / 'nv-public.txt').write_bytes(tool('tpm2_nvreadpublic'))
        (OUTPUT / 'packages.txt').write_bytes(tool('dpkg-query', '-W', 'swtpm', 'libtpms0', 'tpm2-tools', 'qemu-system-x86', 'ovmf'))
        tool('tpm2_shutdown', '-c')
    finally:
        stop(child)

def campaign():
    results = {'passed': False, 'results': []}
    try:
        for name in verdict.CASES:
            state = PRIVATE / (name + '-state')
            shutil.copytree(PRIVATE / 'base-state', state)
            if name in ('release-missing-object', 'release-management-change', 'release-counter-change'):
                work = PRIVATE / (name + '-prepare')
                work.mkdir(mode=448)
                log = OUTPUT / (name + '.mutation.log')
                tool = lambda *args: run(*args, cwd=work, log=log)
                child, _ = tpm(work, state, server=True)
                try:
                    if name == 'release-missing-object':
                        tool('tpm2_evictcontrol', '-C', 'o', '-P', 'file:/fixture/owner.auth', '-c', '0x81000040')
                    else:
                        if name == 'release-counter-change':
                            tool('tpm2_nvincrement', '-P', 'file:/fixture/nv.auth', INDICES[0])
                        tool('tpm2_nvwrite', '-P', 'file:/fixture/nv.auth', '-i', FIXTURE / ('counter-slot' if name == 'release-counter-change' else 'changed-selection/slot0.bin'), INDICES[1])
                    tool('tpm2_shutdown', '-c')
                finally:
                    stop(child)
            enrollment = {'release-signature': 'bad-enrollment', 'release-management-change': 'changed-enrollment', 'release-counter-change': 'counter-enrollment'}.get(name, 'enrollment')
            results['results'].append(boot(name, state, enrollment=None if name == 'release-missing' else enrollment, guard='other-guard.efi' if name == 'release-other-guard' else 'guard.efi', selection='changed-selection' if name == 'release-management-change' else 'selection'))
            print('PASS', name, flush=True)
        results['passed'] = True
    except BaseException as error:
        results['error'] = type(error).__name__ + ': ' + str(error)
        raise
    finally:
        (OUTPUT / 'campaign.json').write_text(json.dumps(results, indent=2) + '\n')
if __name__ == '__main__':
    {'capture': capture, 'provision': provision, 'campaign': campaign}[sys.argv[1]]()
