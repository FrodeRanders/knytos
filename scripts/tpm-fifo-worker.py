#!/usr/bin/env python3
"""Disposable host-driven register fixture; no guest firmware/CPU executes."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

OUTPUT=Path('/out')
stopping=False
def stop_requested(_signal,_frame):
    global stopping
    stopping=True
signal.signal(signal.SIGTERM,stop_requested)
def stop(child):
    if child is None: return
    if child.poll() is None:
        child.terminate()
        try: child.wait(timeout=3)
        except subprocess.TimeoutExpired: child.kill();child.wait(timeout=3)
    else: child.wait()
def run(command,**kwargs):
    r=subprocess.run(command,capture_output=True,timeout=30,check=False,**kwargs)
    with (OUTPUT/'preparation.log').open('ab') as log: log.write(r.stdout+r.stderr)
    r.check_returncode()
    return r.stdout
def main():
    arch,expect=sys.argv[1:]
    state=Path('/tmp/fifo-state');state.mkdir()
    socket='/tmp/fifo-tpm.sock'
    os.environ['TPM2TOOLS_TCTI']='swtpm:path='+socket
    tpm_args=['swtpm','socket','--tpm2','--tpmstate',f'dir={state}','--ctrl',f'type=unixio,path={socket}.ctrl','--flags','not-need-init']
    tpm=qemu=None
    with (OUTPUT/'tpm.log').open('wb') as tpm_log,(OUTPUT/'qemu.log').open('wb') as qemu_log:
        try:
            tpm=subprocess.Popen(tpm_args+['--server',f'type=unixio,path={socket}','--flags','not-need-init,startup-clear'],stdout=tpm_log,stderr=tpm_log)
            deadline=time.monotonic()+10
            while True:
                ready=subprocess.run(['tpm2_getcap','properties-fixed'],capture_output=True,timeout=2)
                if ready.returncode==0: break
                if tpm.poll() is not None or stopping or time.monotonic()>deadline: raise RuntimeError('TPM setup readiness deadline')
                time.sleep(.05)
            auth=Path('/tmp/nv.auth');auth.write_bytes(bytes([56 if expect=='wrong-auth' else 55])*32);auth.chmod(0o600)
            owner='file:/fixture/owner.auth';authorization='file:'+str(auth)
            run(['tpm2_changeauth','-c','owner',owner])
            for index,size,attributes,file in [
                ('0x1500040','8','authread|authwrite|nt=counter|no_da|write_stclear',None),
                ('0x1500041','552','authread|authwrite|writeall|no_da|write_stclear','slot0.bin'),
                ('0x1500042','552','authread|authwrite|writeall|no_da|write_stclear','slot1.bin')]:
                run(['tpm2_nvdefine','-C','o','-P',owner,'-p',authorization,'-s',size,'-a',attributes,index])
                if file: run(['tpm2_nvwrite','-P',authorization,'-i','/fixture/'+file,index])
            run(['tpm2_nvincrement','-P',authorization,'0x1500040'])
            if int.from_bytes(run(['tpm2_nvread','-P',authorization,'-s','8','0x1500040']),'big')!=1: raise RuntimeError('unexpected fresh counter')
            run(['tpm2_nvincrement','-P',authorization,'0x1500040'])
            (OUTPUT/'nv-public.txt').write_bytes(run(['tpm2_nvreadpublic']))
            (OUTPUT/'packages.txt').write_bytes(run(['dpkg-query','-W','qemu-system-arm','qemu-system-x86','swtpm','libtpms0','tpm2-tools']))
            run(['tpm2_shutdown','-c']);stop(tpm);tpm=None
            for path in [Path(socket),Path(socket+'.ctrl')]: path.unlink(missing_ok=True)
            tpm=subprocess.Popen(tpm_args,stdout=tpm_log,stderr=tpm_log)
            deadline=time.monotonic()+10
            while not Path(socket+'.ctrl').exists():
                if tpm.poll() is not None or stopping or time.monotonic()>deadline: raise RuntimeError('TPM restart socket deadline')
                time.sleep(.05)
            command=['qemu-system-aarch64' if arch=='aarch64' else 'qemu-system-x86_64',
                '-machine','virt,gic-version=3' if arch=='aarch64' else 'q35','-cpu','max','-m','256M',
                '-S','-display','none','-serial','none','-monitor','none','-nic','none','-nodefaults',
                '-chardev',f'socket,id=chrtpm,path={socket}.ctrl','-tpmdev','emulator,id=tpm0,chardev=chrtpm',
                '-device',('tpm-tis-device' if arch=='aarch64' else 'tpm-tis')+',tpmdev=tpm0']
            if arch=='aarch64':
                dump=command.copy();dump[2]+=',dumpdtb=/out/platform.dtb';run(dump)
                command+=['-dtb','/out/platform.dtb']
            command+=['-qtest','unix:/tmp/fifo-qtest.sock,server=on,wait=off','-qtest-log','/dev/null']
            (OUTPUT/'platform.json').write_text(json.dumps({'arch':arch,'cpus_paused':True,'firmware':False,'command':command,'quiescence':'new exclusive reset device; setup traffic ended; CPUs never run'},indent=2)+'\n')
            qemu=subprocess.Popen(command,stdout=qemu_log,stderr=qemu_log)
            deadline=time.monotonic()+10
            while not Path('/tmp/fifo-qtest.sock').exists():
                if qemu.poll() is not None or stopping or time.monotonic()>deadline: raise RuntimeError('QEMU qtest readiness deadline')
                time.sleep(.05)
            (OUTPUT/'ready.json').write_text('{"ready":true}\n')
            while not stopping:
                if qemu.poll() is not None or tpm.poll() is not None: raise RuntimeError('fixture peer exited')
                time.sleep(.05)
        finally:
            stop(qemu);stop(tpm)
            (OUTPUT/'disposal.json').write_text(json.dumps({'qemu_reaped':True,'tpm_reaped':True,'qemu_exit':None if qemu is None else qemu.returncode,'tpm_exit':None if tpm is None else tpm.returncode})+'\n')
if __name__=='__main__':
    try: main()
    except BaseException as error:
        (OUTPUT/'failure.txt').write_text(type(error).__name__+': '+str(error)+'\n')
        raise
