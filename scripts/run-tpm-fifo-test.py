#!/usr/bin/env python3
"""Host-driven QEMU FIFO/MMIO qualification; guest CPUs remain paused."""
import tomllib
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import uuid
ROOT=Path(__file__).resolve().parents[1]
HOST_TOOLCHAIN = tomllib.loads((ROOT / "tools/cluster-sign/rust-toolchain.toml").read_text())["toolchain"]["channel"]
IMAGE='knytos-tpm-fifo-test:local'
def run(command,log,*,env=None,cwd=ROOT,timeout=120):
    with log.open('ab') as stream:
        child=subprocess.Popen([str(x) for x in command],stdout=stream,stderr=stream,env=env,cwd=cwd,start_new_session=True)
        try: status=child.wait(timeout=timeout)
        finally:
            if child.poll() is None:
                os.killpg(child.pid,signal.SIGTERM)
                try:child.wait(timeout=5)
                except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
        if status!=0:raise RuntimeError('fixture command failed: '+str(command[0]))
def docker(*args):return subprocess.check_output(['docker',*args],stderr=subprocess.STDOUT,timeout=30)
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False);output=args.output.resolve();log=output/'preparation.log'
    result={'passed':False,'scope':'host-driven QEMU FIFO MMIO with guest CPUs paused; no native kernel/firmware, measured boot, custody or physical qualification','results':[]}
    sources=['Cargo.lock', "tools/cluster-sign/rust-toolchain.toml",'docker/tpm-fifo-test/Dockerfile','scripts/run-tpm-fifo-test.py','scripts/tpm-fifo-worker.py','scripts/tpm-fifo-bridge.py','crates/knytos-launch/src/trust/installation/tpm2.rs','crates/knytos-launch/src/trust/installation/tpm2/fifo.rs','crates/knytos-launch/src/trust/installation/tpm2/fifo/fdt.rs','crates/knytos-launch/src/trust/installation/tpm2/mmio.rs','crates/knytos-launch/src/trust/installation/tpm2/fence.rs','crates/knytos-launch/src/trust/installation/tpm2/recipient.rs','crates/knytos-launch/tests/installation_fifo.rs','crates/knytos-launch/tests/installation_fifo_fdt.rs','crates/knytos-launch/tests/installation_fifo_qemu.rs','crates/knytos-launch/examples/generate_boot_guard_fixture.rs']
    result['sources_sha256']={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in sources}
    try:
        run(['docker','build','-t',IMAGE,ROOT/'docker/tpm-fifo-test'],log,timeout=300)
        result['image_id']=json.loads(docker('image','inspect',IMAGE))[0]['Id']
        with tempfile.TemporaryDirectory(prefix='fifo-',dir=ROOT/'target') as temporary:
            private=Path(temporary);private.chmod(0o700)
            for name in ['loader','configuration','kernel']:(private/name).write_bytes(('public '+name).encode())
            selection=private/'selection'
            run(['cargo',f"+{HOST_TOOLCHAIN}",'run','--locked','--offline','--manifest-path',ROOT/'crates/knytos-launch/Cargo.toml','--example','generate_boot_guard_fixture','--',selection,private/'loader',private/'configuration',private/'kernel','-'],log,cwd='/private/tmp',timeout=120)
            for name in ['installation.bin','slot0.bin','slot1.bin']:shutil.copyfile(selection/name,private/name)
            (private/'owner.auth').write_bytes(os.urandom(32));(private/'owner.auth').chmod(0o600)
            shutil.copyfile(ROOT/'scripts/tpm-fifo-worker.py',private/'worker.py');shutil.copyfile(ROOT/'scripts/tpm-fifo-bridge.py',private/'bridge.py')
            for arch,expected in [('aarch64','valid'),('aarch64','wrong-auth'),('x86_64','valid')]:
                name=arch+'-'+expected;case=output/name;case.mkdir();container='knytos-fifo-'+uuid.uuid4().hex;verdict={'case':name,'passed':False}
                try:
                    docker('run','--detach','--network','none','--name',container,'--mount',f'type=bind,src={private},dst=/fixture,readonly','--mount',f'type=bind,src={case},dst=/out',result['image_id'],'python3','/fixture/worker.py',arch,expected)
                    deadline=time.monotonic()+30
                    while not (case/'ready.json').exists():
                        if (case/'failure.txt').exists() or time.monotonic()>deadline:raise RuntimeError('paused QEMU fixture readiness failed')
                        time.sleep(.1)
                    # Preserve only public input and DTB alongside the host test.
                    shutil.copyfile(private/'installation.bin',case/'installation.bin')
                    environment=dict(os.environ,KNYTOS_FIFO_CONTAINER=container,KNYTOS_FIFO_INPUT=str(case),KNYTOS_FIFO_ARCH=arch,KNYTOS_FIFO_EXPECT=expected)
                    run(['cargo',f"+{HOST_TOOLCHAIN}",'test','--locked','--offline','--manifest-path',ROOT/'crates/knytos-launch/Cargo.toml','--test','installation_fifo_qemu','--','--ignored','--nocapture'],case/'test.log',env=environment,cwd='/private/tmp',timeout=120)
                    text=(case/'test.log').read_text();marker='FIFO QEMU: exact authorization rejection retained attempted lock owner' if expected=='wrong-auth' else 'FIFO QEMU: exact locked snapshot counter=2 and unmeasured PCRs passed'
                    if marker not in text or 'test result: ok. 1 passed; 0 failed' not in text:raise RuntimeError('incomplete FIFO test verdict')
                    verdict['passed']=True
                finally:
                    try:
                        docker('stop','--time','10',container)
                        state=json.loads(docker('inspect',container))[0]['State']
                        verdict['worker_exit_code']=state['ExitCode']
                        if state['Running'] or not (case/'disposal.json').exists():raise RuntimeError('unconfirmed fixture process disposal')
                        if verdict['passed'] and state['ExitCode']!=0:raise RuntimeError('fixture worker failed')
                    finally:
                        removal=subprocess.run(['docker','rm','--force',container],capture_output=True,timeout=30)
                        absent=subprocess.run(['docker','inspect',container],capture_output=True,timeout=30)
                        if removal.returncode!=0 or absent.returncode!=1 or b'no such object' not in absent.stderr.lower():raise RuntimeError('unconfirmed FIFO container disposal')
                    result['results'].append(verdict)
        result['passed']=True
    except BaseException as error:
        result['error']=type(error).__name__+': '+str(error);raise
    finally:(output/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Passed three paused-QEMU FIFO device cases. Evidence in',output)
if __name__=='__main__':main()
