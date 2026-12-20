#!/usr/bin/env python3
"""Apply timing-only hooks to the exact official QEMU 11.1.3 source files."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path

EXPECTED = {
    'util/main-loop.c':'70384823d9fc7f78785019be5bd521e1b18a70b5a98eb844db53c9704f39b7ea',
    'target/arm/helper.c':'314542e712669a63ee1db3a40dce93f1782530deeb05959073bba44b48221af2',
    'system/meson.build':'7c76099d1c85d5db6c3c8d6291fd2dc8e3cfcaf78577b0027e985ac6999e3ce5',
    'system/trace-events':'76981e7ec02d80502473d44aaac37be7501d9b25064ea57f09197fb0b50d852c',
}

def sha(data):return hashlib.sha256(data).hexdigest()
def replace(text,old,new):
    assert text.count(old)==1, 'nonunique patch context'
    return text.replace(old,new)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--patch',type=Path,required=True)
    p.add_argument('--record',type=Path,required=True)
    a=p.parse_args();own=Path(__file__).resolve().parent
    before={name:(a.source/name).read_bytes() for name in EXPECTED}
    assert all(sha(data)==EXPECTED[name] for name,data in before.items()), 'source identity mismatch'
    after={name:data.decode() for name,data in before.items()}
    after['util/main-loop.c']=replace(after['util/main-loop.c'],
        '#include "qemu/main-loop.h"', '#include "qemu/main-loop.h"\n#include "system/knytos-timer-probe.h"')
    after['util/main-loop.c']=replace(after['util/main-loop.c'],
        '    ret = qemu_poll_ns((GPollFD *)gpollfds->data, gpollfds->len, timeout);',
        '    knytos_probe_poll_begin(timeout);\n    ret = qemu_poll_ns((GPollFD *)gpollfds->data, gpollfds->len, timeout);\n    knytos_probe_poll_return(ret);')
    after['util/main-loop.c']=replace(after['util/main-loop.c'],
        '    qemu_clock_run_all_timers();',
        '    knytos_probe_timers_begin();\n    qemu_clock_run_all_timers();\n    knytos_probe_finish();')
    after['target/arm/helper.c']=replace(after['target/arm/helper.c'],
        '#include "qemu/timer.h"','#include "qemu/timer.h"\n#include "system/knytos-timer-probe.h"')
    old='''void arm_gt_vtimer_cb(void *opaque)
{
    ARMCPU *cpu = opaque;

    gt_recalc_timer(cpu, GTIMER_VIRT);
}'''
    new='''void arm_gt_vtimer_cb(void *opaque)
{
    ARMCPU *cpu = opaque;

    knytos_probe_vtimer(CPU(cpu)->cpu_index,
                       cpu->env.cp15.c14_timer[GTIMER_VIRT].cval,
                       cpu->env.cp15.cntvoff_el2, gt_cntfrq_period_ns(cpu));
    gt_recalc_timer(cpu, GTIMER_VIRT);
}'''
    after['target/arm/helper.c']=replace(after['target/arm/helper.c'],old,new)
    after['system/meson.build']=replace(after['system/meson.build'],
        "  'cpu-timers.c',","  'cpu-timers.c',\n  'knytos-timer-probe.c',")
    after['system/trace-events']+='''
# knytos-timer-probe.c (experimental, timing data only)
knytos_main_poll(uint64_t epoch, int64_t request, int ms, int64_t bv, int64_t ev, int64_t bm, int64_t em, int result, int error, unsigned flags) "epoch=%"PRIu64" req=%"PRId64" ms=%d bv=%"PRId64" ev=%"PRId64" bm=%"PRId64" em=%"PRId64" result=%d errno=%d flags=%u"
knytos_vtimer_expiry(uint64_t epoch, uint32_t cpu, uint64_t cval, uint64_t offset, uint64_t period, int64_t v, int64_t m, int64_t rv, int64_t rm, unsigned flags) "epoch=%"PRIu64" cpu=%u cval=%"PRIu64" offset=%"PRIu64" period=%"PRIu64" v=%"PRId64" m=%"PRId64" rv=%"PRId64" rm=%"PRId64" flags=%u"
'''
    for source,dest in [('context.h','include/system/knytos-timer-context.h'),
                        ('probe.h','include/system/knytos-timer-probe.h'),
                        ('probe.c','system/knytos-timer-probe.c')]:
        assert not (a.source/dest).exists(), 'probe target already exists'
        before[dest]=b'';after[dest]=(own/source).read_text()
    patch=''.join(''.join(difflib.unified_diff(before[name].decode().splitlines(True),text.splitlines(True),
        fromfile='a/'+name if before[name] else '/dev/null',tofile='b/'+name)) for name,text in after.items())
    a.patch.write_text(patch)
    for name,text in after.items():(a.source/name).write_text(text)
    record=dict(source_files_before_sha256={n:sha(d) for n,d in before.items()},
                source_files_after_sha256={n:sha(t.encode()) for n,t in after.items()},patch_sha256=sha(patch.encode()))
    a.record.write_text(json.dumps(record,indent=2)+'\n')
    print('Applied identity-gated QEMU timer observation patch')

if __name__=='__main__':main()
