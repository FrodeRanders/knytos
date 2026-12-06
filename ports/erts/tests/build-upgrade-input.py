#!/usr/bin/env python3
"""Build three signed-in-image code generations and stock/native service inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[3]
SOURCES = [ROOT/'ports/erts/tests'/name for name in (
    'upgrade_target.erl','upgrade_service.erl','upgrade_service.app','build-upgrade-input.py')]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--erlc',default='erlc')
    parser.add_argument('--erl',default='erl')
    args = parser.parse_args()
    out = args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    record = dict(sources={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in SOURCES},commands=[])

    def save():
        (out/'build.json').write_text(json.dumps(record,indent=2)+'\n')

    def run(label,command):
        entry = dict(command=[str(x) for x in command]);record['commands'].append(entry);save()
        with (out/(label+'.txt')).open('w') as log:
            result = subprocess.run(entry['command'],stdout=log,stderr=subprocess.STDOUT)
        entry['exit_code'] = result.returncode;save();result.check_returncode()

    flags = ['+deterministic','+no_debug_info','+no_line_info']
    payloads = []
    for version in (1,2,3):
        directory = out/str(version);directory.mkdir()
        run('compile-'+str(version),[args.erlc,*flags,'-DVERSION='+str(version),'-o',directory,SOURCES[0]])
        payloads.append((directory/'upgrade_target.beam').read_bytes())
    generated = '-module(upgrade_versions).\n-export([code/1]).\n'
    generated += ';\n'.join('code('+str(n)+') -> <<'+','.join(map(str,b))+ '>>'
                           for n,b in enumerate(payloads,1))+'.\n'
    source = out/'upgrade_versions.erl';source.write_text(generated)
    for profile in ('host','ebin'):
        directory = out/profile;directory.mkdir()
        native = ['-DKNYTOS_ERTS_NATIVE'] if profile=='ebin' else []
        run('compile-'+profile,[args.erlc,*flags,*native,'-o',directory,SOURCES[1],source])
        shutil.copyfile(SOURCES[2],directory/'upgrade_service.app')
    for count in (1,2):
        run('host-'+str(count),[args.erl,'+S'+str(count)+':'+str(count),'+SDcpu1','+SDio1',
            '-noshell','-pa',out/'host','-s','upgrade_service','reference'])
    record['files'] = {str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in sorted(out.rglob('*')) if p.suffix in ('.erl','.beam','.app')}
    save()
    print('Built signed-payload upgrade inputs and passed both stock OTP references:',out)


if __name__=='__main__':main()
