#!/usr/bin/env python3
"""Compile the hosted probe against instrumented clocks and upstream conversion."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[3]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--qemu-source',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    inc=out/'include';(inc/'qemu').mkdir(parents=True);(inc/'system').mkdir()
    source=ROOT/'ports/erts/qemu-probe'
    shutil.copyfile(source/'context.h',inc/'system/knytos-timer-context.h')
    shutil.copyfile(source/'probe.h',inc/'system/knytos-timer-probe.h')
    (inc/'qemu/osdep.h').write_text('#include <errno.h>\n#include <stdbool.h>\n#include <stdint.h>\n')
    (inc/'qemu/atomic.h').write_text('''#define qatomic_read(p) __atomic_load_n(p,__ATOMIC_SEQ_CST)
#define qatomic_set(p,v) __atomic_store_n(p,v,__ATOMIC_SEQ_CST)
#define qatomic_fetch_inc(p) __atomic_fetch_add(p,1,__ATOMIC_SEQ_CST)
''')
    (inc/'qemu/timer.h').write_text('''#include <stdint.h>
enum {QEMU_CLOCK_REALTIME,QEMU_CLOCK_VIRTUAL};
int64_t qemu_clock_get_ns(int);
int qemu_timeout_ns_to_ms(int64_t);
''')
    (inc/'trace.h').write_text('''#include <stdbool.h>
#include <stdint.h>
#define TRACE_KNYTOS_MAIN_POLL 1
#define TRACE_KNYTOS_VTIMER_EXPIRY 2
bool test_trace_enabled(int);
#define trace_event_get_state(id) test_trace_enabled(id)
void trace_knytos_main_poll(uint64_t,int64_t,int,int64_t,int64_t,int64_t,int64_t,int,int,unsigned);
void trace_knytos_vtimer_expiry(uint64_t,uint32_t,uint64_t,uint64_t,uint64_t,int64_t,int64_t,int64_t,int64_t,unsigned);
''')
    upstream=(a.qemu_source/'util/qemu-timer.c').read_text()
    start=upstream.index('int qemu_timeout_ns_to_ms(');end=upstream.index('\n}\n',start)+3
    body=upstream[start:end]
    (out/'conversion.c').write_text('''/* Upstream QEMU conversion; see source identity in result.json. */
#include <stdint.h>
#include <limits.h>
#define SCALE_MS 1000000
#define DIV_ROUND_UP(n,d) (((n)+(d)-1)/(d))
#define MIN(a,b) ((a)<(b)?(a):(b))
'''+body)
    commands=[['clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-pthread',
        '-fsanitize=undefined','-fno-sanitize-recover=all','-I',inc,source/'probe.c',
        source/'host.c',out/'conversion.c','-o',out/'probe'],[out/'probe']]
    for i,c in enumerate(commands):
        with (out/f'command-{i}.txt').open('w') as log:
            subprocess.run(list(map(str,c)),stdout=log,stderr=subprocess.STDOUT,check=True,timeout=60)
    record=dict(controls=(out/'command-1.txt').read_text().splitlines(),
        conversion_sha256=hashlib.sha256(body.encode()).hexdigest(),
        sources_sha256={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest()
            for f in [source/n for n in ('probe.c','probe.h','context.h','host.c')]+[Path(__file__).resolve()]},
        commands=[list(map(str,c)) for c in commands])
    (out/'result.json').write_text(json.dumps(record,indent=2)+'\n')
    print('Passed seven hosted probe groups under UBSan')

if __name__=='__main__':main()
