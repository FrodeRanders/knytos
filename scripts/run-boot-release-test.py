#!/usr/bin/env python3
"""Disposable native recipient release with separately approved enrollment."""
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
IMAGE = 'knytos-boot-guard-test:local'

def module(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / file)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--kernel', type=Path, required=True)
    parser.add_argument('--openssl', type=Path, default=Path(shutil.which('openssl') or 'openssl'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    result = {'passed': False, 'scope': 'native x86 TPM policy-only recipient release and management authentication under approved fixture enrollment; no kernel secret transfer or production platform/channel qualification'}
    sources = ['Cargo.toml', 'Cargo.lock', "tools/cluster-sign/rust-toolchain.toml", 'rust-toolchain.toml', 'tools/boot-guard/Cargo.toml', 'crates/knytos-launch/Cargo.toml', 'docker/boot-guard-test/Dockerfile', 'scripts/run-boot-release-test.py', 'scripts/boot-release-test-worker.py', 'scripts/boot-release-results.py', 'scripts/run-boot-guard-test.py', 'scripts/run-secure-boot-test.py', 'scripts/prepare-management-tls-fixture.py']
    sources += ['scripts/tests/test-boot-release-results.py']
    sources += [str(p.relative_to(ROOT)) for base in (ROOT / 'crates/knytos-launch/src', ROOT / 'crates/knytos-launch/examples', ROOT / 'tools/boot-guard/src') for p in sorted(base.rglob('*.rs'))]
    result['sources_sha256'] = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sources}
    environment = dict(os.environ, CARGO_NET_OFFLINE='true')
    environment['PATH'] = str(args.openssl.resolve().parent) + os.pathsep + os.environ['PATH']
    preparation = output / 'preparation.log'

    def run(command, timeout=120, cwd=ROOT):
        completed = subprocess.run([str(x) for x in command], cwd=cwd, env=environment, capture_output=True, timeout=timeout)
        with preparation.open('ab') as log:
            log.write(completed.stdout + completed.stderr)
        completed.check_returncode()
        return completed.stdout

    def example(name, *arguments):
        return run(['cargo', f"+{HOST_TOOLCHAIN}", 'run', '--locked', '--offline', '--manifest-path', ROOT / 'crates/knytos-launch/Cargo.toml', '--example', name, '--', *arguments], timeout=300, cwd='/private/tmp' if Path('/private/tmp').exists() else '/tmp')
    container = 'knytos-release-' + uuid.uuid4().hex
    try:
        run(['docker', 'build', '-t', IMAGE, ROOT / 'docker/boot-guard-test'], timeout=300)
        result['image_id'] = json.loads(run(['docker', 'image', 'inspect', IMAGE]))[0]['Id']
        with tempfile.TemporaryDirectory(prefix='boot-release-', dir=ROOT / 'target') as temporary:
            private = Path(temporary)
            private.chmod(448)
            for name, data in (('recipient.key', os.urandom(32)), ('owner.auth', os.urandom(32)), ('nv.auth', bytes([55]) * 32)):
                path = private / name
                path.write_bytes(data)
                path.chmod(384)
            try:
                run(['docker', 'run', '--detach', '--network', 'none', '--name', container, '--mount', f'type=bind,src={private},dst=/fixture,readonly', result['image_id']])
                run(['docker', 'cp', f'{container}:/usr/share/OVMF/OVMF_VARS_4M.fd', private / 'template.fd'])
                secure = module('secure', 'run-secure-boot-test.py')
                certificates, variables = secure.prepare_firmware_authority(private, output, private / 'template.fd', args.openssl, ROOT / 'target/secure-boot-tools/venv/bin/virt-fw-vars', preparation)
                shutil.copyfile(variables, private / 'vars.fd')
                run(['cargo', '+nightly-2026-11-14', 'build', '--locked', '--offline', '--manifest-path', ROOT / 'tools/boot-guard/Cargo.toml', '--target', 'x86_64-unknown-uefi', '--features', 'recipient-fixture'], timeout=300, cwd='/private/tmp' if Path('/private/tmp').exists() else '/tmp')
                signer = ROOT / 'target/secure-boot-tools/osslsigncode-build/osslsigncode'
                binaries = ROOT / 'target/x86_64-unknown-uefi/debug'

                def sign(source, destination):
                    run([signer, 'sign', '-h', 'sha256', '-certs', certificates['db'][1], '-key', certificates['db'][0], '-in', source, '-out', destination])
                sign(binaries / 'knytos-boot-guard.efi', private / 'guard.efi')
                sign(binaries / 'knytos-boot-sentinel.efi', private / 'loader.efi')
                module('guard', 'run-boot-guard-test.py').distinct_pe(binaries / 'knytos-boot-guard.efi', private / 'other.efi')
                sign(private / 'other.efi', private / 'other-guard.efi')
                result['approved_fixture_sha256'] = {name: hashlib.sha256((private / name).read_bytes()).hexdigest() for name in ('guard.efi', 'vars.fd')}
                result['firmware_sha256'] = run(['docker', 'exec', container, 'sha256sum', '/usr/share/OVMF/OVMF_CODE_4M.secboot.fd']).decode().split()[0]
                (private / 'config').write_bytes(b'public native release fixture\n')
                shutil.copyfile(args.kernel, private / 'kernel')
                run(['python3', '-B', '-c', "import importlib.util,sys; from pathlib import Path; s=importlib.util.spec_from_file_location('credentials',sys.argv[1]); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); m.prepare_credentials(Path(sys.argv[2]))", ROOT / 'scripts/prepare-management-tls-fixture.py', private / 'credentials'])
                example('generate_boot_handoff_management', private / 'credentials', private / 'resources', private / 'recipient.key')
                (private / 'changed-management').write_bytes((private / 'resources/good.bin').read_bytes() + b'x')
                for selection, management in (('selection', 'resources/good.bin'), ('changed-selection', 'changed-management')):
                    example('generate_boot_guard_fixture', private / selection, private / 'loader.efi', private / 'config', private / 'kernel', private / management, private / 'recipient.key')
                if (private / 'selection/policy.bin').read_bytes() != (private / 'changed-selection/policy.bin').read_bytes():
                    raise RuntimeError('management control changed the signed boot policy')
                public = output / 'public'
                public.mkdir()
                for source, target in (('selection/installation.bin', 'installation.bin'), ('changed-selection/installation.bin', 'changed-installation.bin'), ('selection/policy.bin', 'policy.bin'), ('resources/good.bin', 'management.sealed')):
                    shutil.copyfile(private / source, public / target)
                result['shared_signed_policy_sha256'] = hashlib.sha256((private / 'selection/policy.bin').read_bytes()).hexdigest()
                slot = bytearray((private / 'selection/slot0.bin').read_bytes())
                slot[:8] = (3).to_bytes(8, 'big')
                slot[520:] = hashlib.sha256(slot[:520]).digest()
                (private / 'counter-slot').write_bytes(slot)
                for file in ('boot-release-test-worker.py', 'boot-release-results.py'):
                    run(['docker', 'cp', ROOT / 'scripts' / file, f'{container}:/tmp/{file}'])

                def stage(name):
                    try:
                        run(['docker', 'exec', container, 'python3', '/tmp/boot-release-test-worker.py', name], timeout=600 if name == 'campaign' else 180)
                    finally:
                        run(['docker', 'cp', f'{container}:/tmp/evidence/.', output])
                stage('capture')
                stage('provision')
                for selection, counter, name in (('selection', 2, 'enrollment'), ('changed-selection', 2, 'changed-enrollment'), ('selection', 3, 'counter-enrollment')):
                    example('generate_boot_release_enrollment', private / selection / 'installation.bin', counter, output / 'pcr.expected', output / 'release.policy', output / 'recipient.name', private / name)
                bad = bytearray((private / 'enrollment').read_bytes())
                bad[-1] ^= 1
                (private / 'bad-enrollment').write_bytes(bad)
                result['artifacts_sha256'] = {name: hashlib.sha256((private / name).read_bytes()).hexdigest() for name in ('guard.efi', 'other-guard.efi', 'loader.efi', 'config', 'kernel', 'resources/good.bin', 'selection/installation.bin', 'changed-selection/installation.bin', 'enrollment', 'changed-enrollment', 'counter-enrollment')}
                for name in ('enrollment', 'changed-enrollment', 'counter-enrollment'):
                    shutil.copyfile(private / name, output / name)
                stage('campaign')
                campaign = json.loads((output / 'campaign.json').read_text())
                expected = module('release_verdict', 'boot-release-results.py').CASES
                if not campaign['passed'] or [item['case'] for item in campaign['results']] != list(expected):
                    raise RuntimeError('incomplete native release campaign')
                result['results'] = campaign['results']
                result['passed'] = True
            finally:
                cleanup = subprocess.run(['docker', 'rm', '--force', container], capture_output=True, timeout=60)
                if cleanup.returncode and b'No such container' not in cleanup.stderr:
                    result['passed'] = False
                    raise RuntimeError('unconfirmed native release fixture disposal')
    except BaseException as error:
        result['error'] = type(error).__name__ + ': ' + str(error)
        raise
    finally:
        (output / 'results.json').write_text(json.dumps(result, indent=2) + '\n')
    print('Native TPM recipient release passed. Evidence in', output)
if __name__ == '__main__':
    main()
