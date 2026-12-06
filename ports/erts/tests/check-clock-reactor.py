#!/usr/bin/env python3
"""Check refresh admission, retained samples and terminal policies under UBSan."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parents[3]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    sources=[ROOT/'ports/erts'/n for n in ('erts_clock_reactor.c','erts_clock_reactor.h',
                                         'erts_system_time.h','erts_monotonic.h','tests/clock-reactor-host.c',
                                         'tests/check-clock-reactor.py')]+[ROOT/'ports/libc/include/knytos.h']
    command=['clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=undefined',
             '-fno-sanitize-recover=all','-DKNYTOS_NATIVE_WORKERS','-I',ROOT/'ports/erts',
             '-I',ROOT/'ports/libc/include',sources[0],sources[4],'-o',out/'policy']
    record=dict(inputs_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in sources},commands=[],cases=[])
    def run(label,cmd):
        cmd=list(map(str,cmd));record['commands'].append(cmd)
        with (out/(label+'.txt')).open('w') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
    run('compile',command)
    for n,name in enumerate(('deadlines-and-role','busy-retains-sample','busy-terminal',
        'wait-rejected','query-unavailable','sample-expired','clock-unavailable','log-unavailable','deadline-overflow','query-busy-terminal')):
        run(name,[out/'policy',str(n)]);record['cases'].append(dict(name=name,passed=True))
    (out/'result.json').write_text(json.dumps(record,indent=2)+'\n')
    print('Passed ten clock-reactor policy cases under UBSan')
if __name__=='__main__':main()
