#!/usr/bin/env python3
"""Execute exact pinned block/IOV hash bodies on the host, original and corrected."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

def digest(data):
    return hashlib.sha256(data).hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--otp-source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    source=(args.otp_source/'erts/emulator/beam/erl_term_hashing.c').read_text()
    header=(args.otp_source/'erts/emulator/beam/erl_term_hashing.h').read_text()
    start=source.index('/* Hash function suggested by Bob Jenkins. */')
    function=source.index('\nerts_iov_block_hash(Uint32 *')
    end=source.index('\n}\n',function)+3
    body=source[start:end]
    assert body.count('no_final_bytes = (Uint) bsz;')==1
    structs=header[header.index('typedef struct {'):header.index('Uint32 make_hash2')]
    license=source[:source.index('#ifdef HAVE_CONFIG_H')]
    preamble='''#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
typedef uint32_t Uint32;typedef uint64_t Uint;typedef int64_t Sint;typedef unsigned char byte;
typedef struct {void *iov_base;size_t iov_len;} SysIOVec;
#define ERTS_INLINE inline
#define ASSERT assert
#define ERTS_FALLTHROUGH() __attribute__((fallthrough))
#define sys_memcpy memcpy
'''
    harness='''int main(void) {
    byte data[]={1,2,3,4,5};SysIOVec iov[]={{data,2},{data+2,3}};
    ErtsBlockHashState flat;ErtsIovBlockHashState vec;Uint32 a=0,b=0;Uint n=999;
    erts_block_hash_init(&flat,data,5,12345);int da=erts_block_hash(&a,&n,&flat);
    assert(a==block_hash(data,5,12345));n=999;
    erts_iov_block_hash_init(&vec,iov,2,12345);int db=erts_iov_block_hash(&b,&n,&vec);
    printf("flat=%u iov=%u done=%d/%d\\n",a,b,da,db);
    return a==b ? 0 : 1;
}
'''
    compiler=Path(shutil.which('clang')).resolve()
    result={'source_sha256':digest(source.encode()),'header_sha256':digest(header.encode()),
            'extracted_body_sha256':digest(body.encode()),'compiler':str(compiler),
            'compiler_sha256':digest(compiler.read_bytes()),
            'compiler_version':subprocess.check_output([compiler,'--version'],text=True)}
    for name,code,status,expected in [('original',body,1,'flat=2893811518 iov=1114824099 done=1/1'),
                                    ('fixed',body.replace('no_final_bytes = (Uint) bsz;','no_final_bytes = (Uint) bix;'),0,'flat=2893811518 iov=2893811518 done=1/1')]:
        path=args.output/(name+'.c');path.write_text(license+preamble+structs+code+harness)
        command=[str(compiler),'-std=c11','-O2','-Wall','-Werror',str(path),'-o',str(args.output/name)]
        (args.output/(name+'-command.json')).write_text(json.dumps(command,indent=2)+'\n')
        build=subprocess.run(command,capture_output=True,text=True)
        (args.output/(name+'-build.txt')).write_text(build.stdout+build.stderr);build.check_returncode()
        run=subprocess.run([args.output/name],capture_output=True,text=True)
        (args.output/(name+'.txt')).write_text(run.stdout+run.stderr)
        assert run.returncode==status and run.stdout.strip()==expected,(name,run.returncode,run.stdout,run.stderr)
        result[name]={'status':run.returncode,'observation':run.stdout.strip(),
                      'source_sha256':digest(path.read_bytes()),'executable_sha256':digest((args.output/name).read_bytes())}
    result['outcome']='reproduced-and-corrected'
    (args.output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Original split tail differs; corrected split tail matches flat hash 2893811518')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
