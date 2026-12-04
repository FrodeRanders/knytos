/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <float.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "knytos.h"
#include "config.h"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
#include "sys.h"
#include "global.h"
#include "erl_vm.h"
#include "beam_load.h"
#include "beam_catches.h"
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_scheduler_layout.h"
#include "erts_post_scheduler.h"
#include "erts_code_foundation.h"
#include "erts_atom_core.h"
#include "erts_table_core.h"
#include "erts_bif_core.h"
#include "erts_code_storage.h"
#include "erts_trace_metadata.h"
#include "erts_code_lifecycle.h"
#include "erl_trace.h"
#include "beam_bp.h"
#include "hash.h"
#include "bif.h"
#include "big.h"
#include "erl_process_dict.h"
#include "erl_nfunc_sched.h"
#include "erl_bif_table.h"
#include "erl_bits.h"
#include "erl_binary.h"
#include "erl_map.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 545
#endif
#if CASE==550
BIF_RETTYPE erts_original_math_asin_1(BIF_ALIST_1);
#define math_asin_1 erts_original_math_asin_1
#endif
/* Rounded binary64 oracles computed independently with Python/host libm.
 * These vectors check this native implementation within eight ULPs. */
static const struct vector {BifFunction function;double x,y,expected;} vectors[]={
    {math_cos_1,0x1.8000000000000p-1,0x0.0p+0,0x1.769fec655211fp-1},
    {math_cosh_1,0x1.8000000000000p-1,0x0.0p+0,0x1.4b705d1e5d6a8p+0},
    {math_sin_1,0x1.8000000000000p-1,0x0.0p+0,0x1.5cffc16bf8f0dp-1},
    {math_sinh_1,0x1.8000000000000p-1,0x0.0p+0,0x1.a506b2dd3c690p-1},
    {math_tan_1,0x1.8000000000000p-1,0x0.0p+0,0x1.dcfa36110eeebp-1},
    {math_tanh_1,0x1.8000000000000p-1,0x0.0p+0,0x1.45323e552f228p-1},
    {math_acos_1,0x1.0000000000000p-2,0x0.0p+0,0x1.51700e0c14b25p+0},
    {math_acosh_1,0x1.0000000000000p+1,0x0.0p+0,0x1.5124271980434p+0},
    {math_asin_1,0x1.0000000000000p-2,0x0.0p+0,0x1.02be9ce0b87cdp-2},
    {math_asinh_1,0x1.0000000000000p+1,0x0.0p+0,0x1.719218313d087p+0},
    {math_atan_1,0x1.8000000000000p-1,0x0.0p+0,0x1.4978fa3269ee1p-1},
    {math_atanh_1,0x1.0000000000000p-2,0x0.0p+0,0x1.058aefa811451p-2},
    {math_erf_1,0x1.8000000000000p-1,0x0.0p+0,0x1.6c1c9759d0e60p-1},
    {math_erfc_1,0x1.8000000000000p-1,0x0.0p+0,0x1.27c6d14c5e341p-2},
    {math_exp_1,0x1.8000000000000p-1,0x0.0p+0,0x1.0ef9db467dcf8p+1},
    {math_log_1,0x1.0000000000000p+1,0x0.0p+0,0x1.62e42fefa39efp-1},
    {math_log2_1,0x1.0000000000000p+3,0x0.0p+0,0x1.8000000000000p+1},
    {math_log10_1,0x1.9000000000000p+6,0x0.0p+0,0x1.0000000000000p+1},
    {math_sqrt_1,0x1.0000000000000p+1,0x0.0p+0,0x1.6a09e667f3bcdp+0},
    {math_atan2_2,0x1.0000000000000p+0,0x1.0000000000000p+1,0x1.dac670561bb4fp-2},
    {math_pow_2,0x1.0000000000000p+1,0x1.c000000000000p+1,0x1.6a09e667f3bcdp+3},
    {math_ceil_1,-0x1.4000000000000p+0,0x0.0p+0,-0x1.0000000000000p+0},
    {math_floor_1,-0x1.4000000000000p+0,0x0.0p+0,-0x1.0000000000000p+1},
    {math_fmod_2,0x1.6000000000000p+2,0x1.0000000000000p+1,0x1.8000000000000p+0},
};
static struct {
    int argc,armed,joined,forced_errno;unsigned allocations;
    Process process;ErtsHeapFactory factory;ErlOffHeap input_off_heap;
    Eterm input_heap[1024],process_heap[1],*saved_hp,args[24][2];
    Eterm positive_big,negative_big,huge_big,tiny,negative_zero,negative_fraction,maximum,underflow;
    uint64_t input_hash,table_hash;
    struct view {uintptr_t fragments,htop;uint64_t input,fragment_hash,table,fpcr,fpsr;Uint words;int error;} view;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];struct knytos_allocation_stats retained;
    struct erts_knytos_process_snapshot process_index;struct erts_knytos_trace_snapshot trace;
    struct erts_knytos_code_lifecycle_snapshot lifecycle;struct erts_knytos_bif_snapshot bifs;
    struct erts_knytos_atom_snapshot atoms;struct erts_knytos_foundation_snapshot foundation;
    struct erts_knytos_table_snapshot tables;struct erts_knytos_progress_snapshot progress;
    struct erts_knytos_code_snapshot code;struct erts_knytos_post_snapshot post;
    struct erts_knytos_scheduler_snapshot layout;struct erts_knytos_code_storage_snapshot storage;
    ErtsPollSet *set;ErtsSysFdType timer;ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
} experiment;
static uint64_t checksum(const void *p,size_t bytes)
{const byte *b=p;uint64_t h=UINT64_C(14695981039346656037);for(size_t i=0;i<bytes;++i)h=(h^b[i])*UINT64_C(1099511628211);return h;}
static uint64_t control(void){uint64_t x;__asm__ __volatile__("mrs %0, fpcr":"=r"(x));return x;}
static uint64_t status(void){uint64_t x;__asm__ __volatile__("mrs %0, fpsr":"=r"(x));return x;}
static void floating_state(uint64_t cr,uint64_t sr)
{__asm__ __volatile__("msr fpcr, %0\n\tmsr fpsr, %1\n\tisb"::"r"(cr),"r"(sr):"memory");}
static struct view observe(void)
{
    Process *p=&experiment.process;struct view v;memset(&v,0,sizeof(v));
    v.fragments=(uintptr_t)p->mbuf;v.htop=(uintptr_t)p->htop;v.words=p->mbuf_sz;
    v.input=checksum(experiment.input_heap,sizeof(experiment.input_heap))^checksum(experiment.args,sizeof(experiment.args));
    v.table=checksum(vectors,sizeof(vectors));v.fpcr=control();v.fpsr=status();v.error=errno;
    for(ErlHeapFragment *f=p->mbuf;f;f=f->next)v.fragment_hash^=checksum(f->mem,f->used_size*sizeof(Eterm));return v;
}
static void capture(void)
{assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);experiment.view=observe();}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
_Noreturn void __real_abort(void);_Noreturn void __wrap_abort(void);
double __real_acos(double);double __wrap_acos(double);double __real_asin(double);double __wrap_asin(double);
double __wrap_acos(double x){double result=__real_acos(x);if(experiment.forced_errno)errno=experiment.forced_errno;return result;}
double __wrap_asin(double x){double result=__real_asin(x);if(experiment.forced_errno)errno=experiment.forced_errno;return result;}
static int reject(ErtsAlcType_t type)
{if(experiment.armed && type==ERTS_ALC_T_HEAP_FRAG){errno=ENOMEM;capture();return 1;}return 0;}
static void *accepted(void *p,ErtsAlcType_t type,Uint bytes)
{if(p && type==ERTS_ALC_T_HEAP_FRAG){memset(p,0xa5,bytes);++experiment.allocations;}return p;}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint bytes)
{return reject(type) ? NULL : accepted(__real_erts_sys_alloc(type,extra,bytes),type,bytes);}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint bytes)
{return reject(type) ? NULL : accepted(__real_erts_alcu_alloc_ts(type,extra,bytes),type,bytes);}
static void unchanged(void)
{
    struct erts_knytos_bif_snapshot b;assert(erts_knytos_bif_core_snapshot(&b)==0 && !memcmp(&b,&experiment.bifs,sizeof(b)));
    struct erts_knytos_atom_snapshot a;assert(erts_knytos_atom_core_snapshot(&a)==0 && !memcmp(&a,&experiment.atoms,sizeof(a)));
    struct erts_knytos_foundation_snapshot f;assert(erts_knytos_foundation_snapshot(&f)==0 && !memcmp(&f,&experiment.foundation,sizeof(f)));
    struct erts_knytos_table_snapshot t;assert(erts_knytos_table_core_snapshot(&t)==0 && !memcmp(&t,&experiment.tables,sizeof(t)));
    struct erts_knytos_progress_snapshot p;assert(erts_knytos_progress_snapshot(&p)==0 && !memcmp(&p,&experiment.progress,sizeof(p)));
    struct erts_knytos_scheduler_snapshot l;assert(erts_knytos_scheduler_snapshot(&l)==0 && !memcmp(&l,&experiment.layout,sizeof(l)));
    struct erts_knytos_post_snapshot post;assert(erts_knytos_post_scheduler_snapshot(&post)==0 && !memcmp(&post,&experiment.post,sizeof(post)));
    struct erts_knytos_code_snapshot c;assert(erts_knytos_code_foundation_snapshot(&c)==0 && !memcmp(&c,&experiment.code,sizeof(c)));
    struct erts_knytos_code_storage_snapshot s;assert(erts_knytos_code_storage_snapshot(&s)==0 && !memcmp(&s,&experiment.storage,sizeof(s)));
    struct erts_knytos_trace_snapshot trace;assert(erts_knytos_trace_metadata_snapshot(&trace)==0 && !memcmp(&trace,&experiment.trace,sizeof(trace)));
    struct erts_knytos_process_snapshot index,expected=experiment.process_index;
    expected.exit_callbacks+=experiment.joined;
    assert(erts_knytos_process_core_snapshot(&index)==0 && !memcmp(&index,&expected,sizeof(index)) && !index.table_count);
}








_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==545 || CASE==550)__real_abort();
    struct knytos_allocation_stats stats;assert(knytos_allocation_stats(&stats)==KNYTOS_OK);
    assert(stats.blocks==experiment.retained.blocks && stats.requested_bytes==experiment.retained.requested_bytes);
    struct view v=observe();assert(!memcmp(&v,&experiment.view,sizeof(v)) && v.input==experiment.input_hash && v.table==experiment.table_hash);
    assert(experiment.factory.hp==experiment.saved_hp && !experiment.input_off_heap.first && !experiment.process.off_heap.first && !experiment.process.wrt_bins);
    assert(experiment.process.common.id==ERTS_INVALID_PID && !erts_ptab_count(&erts_proc) && !BeamOpsAreInitialized());
    if(CASE==547)assert(v.fragments && v.words==FLOAT_SIZE_OBJECT);
    if(CASE==548 || CASE==549)assert(!knytos_thread_is_startup() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    else {unchanged();struct erts_knytos_code_lifecycle_snapshot x;assert(erts_knytos_code_lifecycle_snapshot(&x)==0 && !memcmp(&x,&experiment.lifecycle,sizeof(x)));}
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==548 || CASE==549) ? EINVAL : EAGAIN));
    static const char message[]="ERTS MATH BIFS terminal rejection retains real Process float fragments numeric input FP state errno and worker borrow PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS MATH BIFS unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static Eterm *reserve(Uint n){return erts_produce_heap(&experiment.factory,n,0);}
static Eterm real(double x){Eterm *p=reserve(FLOAT_SIZE_OBJECT);FloatDef f;f.fd=x;PUT_DOUBLE(f,p);return make_float(p);}
static Eterm call(BifFunction fn,Eterm a,Eterm b)
{typedef Eterm(*Function)(BIF_ALIST);Eterm args[2]={a,b};return ((Function)fn)(&experiment.process,args,NULL);}
static double number(Eterm term){assert(is_float(term));FloatDef f;GET_DOUBLE(term,f);assert(isfinite(f.fd));return f.fd;}
static uint64_t bits(double x){uint64_t b;memcpy(&b,&x,sizeof(b));return b;}
static uint64_t ordered(double x){uint64_t b=bits(x);return b>>63 ? ~b : b|UINT64_C(0x8000000000000000);}
static void expect(BifFunction fn,Eterm a,Eterm b,double expected,unsigned ulps)
{double got=number(call(fn,a,b));uint64_t x=ordered(got),y=ordered(expected);assert((x>y ? x-y : y-x)<=ulps);}
static void bad(BifFunction fn,Eterm a,Eterm b,unsigned reason)
{Uint words=experiment.process.mbuf_sz;experiment.process.freason=EXC_NULL;assert(call(fn,a,b)==THE_NON_VALUE && experiment.process.freason==reason && experiment.process.mbuf_sz==words);experiment.process.freason=EXC_NULL;}
static void build(void)
{
    for(unsigned i=0;i<24;++i){experiment.args[i][0]=real(vectors[i].x);experiment.args[i][1]=real(vectors[i].y);}
    Eterm *p=reserve(2),*next=p;experiment.positive_big=erts_uint64_to_big(UINT64_MAX,&next);assert(next==p+2);
    p=reserve(2);next=p;experiment.negative_big=erts_sint64_to_big(INT64_MIN,&next);assert(next==p+2);
    byte bytes[257]={0};bytes[256]=1;experiment.huge_big=bytes_to_big(bytes,sizeof(bytes),0,reserve(1+(sizeof(bytes)+sizeof(ErtsDigit)-1)/sizeof(ErtsDigit)));assert(is_big(experiment.huge_big));
    experiment.tiny=real(0x1p-1074);experiment.negative_zero=real(-0.0);experiment.negative_fraction=real(-0.25);experiment.maximum=real(DBL_MAX);experiment.underflow=real(-1000.0);
    experiment.saved_hp=experiment.factory.hp;experiment.input_hash=checksum(experiment.input_heap,sizeof(experiment.input_heap))^checksum(experiment.args,sizeof(experiment.args));experiment.table_hash=checksum(vectors,sizeof(vectors));
}
static void legacy_control(void)
{
    Uint before=experiment.process.mbuf_sz;experiment.forced_errno=ERANGE;
    assert(call(math_asin_1,experiment.tiny,NIL)==THE_NON_VALUE && experiment.process.freason==BADARITH && errno==ERANGE);
    experiment.forced_errno=0;assert(experiment.process.mbuf_sz==before+FLOAT_SIZE_OBJECT);experiment.process.freason=EXC_NULL;
    assert(experiment.process.mbuf && number(make_float(experiment.process.mbuf->mem))==0x1p-1074);
}
static void checks(void)
{
    for(unsigned i=0;i<24;++i)expect(vectors[i].function,experiment.args[i][0],experiment.args[i][1],vectors[i].expected,8);
    expect(math_sqrt_1,make_small(4),NIL,2.0,0);expect(math_sqrt_1,experiment.positive_big,NIL,0x1p32,0);expect(math_floor_1,experiment.negative_big,NIL,-0x1p63,0);
    expect(math_fmod_2,experiment.positive_big,make_small(3),1.0,0);expect(math_pow_2,make_small(2),make_small(-1074),0x1p-1074,0);expect(math_exp_1,experiment.underflow,NIL,0.0,0);
    assert(bits(number(call(math_sqrt_1,experiment.negative_zero,NIL)))==bits(-0.0));assert(bits(number(call(math_ceil_1,experiment.negative_fraction,NIL)))==bits(-0.0));
    bad(math_cos_1,am_ok,NIL,BADARG);bad(math_pow_2,make_small(2),am_ok,BADARG);bad(math_sqrt_1,make_small(-1),NIL,BADARITH);bad(math_log_1,make_small(0),NIL,BADARITH);
    bad(math_acos_1,make_small(2),NIL,BADARITH);bad(math_asin_1,make_small(2),NIL,BADARITH);bad(math_acosh_1,make_small(0),NIL,BADARITH);bad(math_atanh_1,make_small(1),NIL,BADARITH);
    bad(math_exp_1,make_small(10000),NIL,BADARITH);bad(math_pow_2,experiment.maximum,make_small(2),BADARITH);bad(math_fmod_2,make_small(1),make_small(0),BADARITH);
    bad(math_sqrt_1,experiment.huge_big,NIL,BADARITH);bad(math_pow_2,make_small(2),experiment.huge_big,BADARITH);
    errno=E2BIG;expect(math_acos_1,make_small(1),NIL,0.0,0);assert(errno==0);expect(math_asin_1,experiment.tiny,NIL,0x1p-1074,0);
    experiment.forced_errno=ERANGE;expect(math_asin_1,experiment.tiny,NIL,0x1p-1074,0);assert(errno==ERANGE);experiment.forced_errno=0;
    Uint before=experiment.process.mbuf_sz;experiment.forced_errno=EDOM;assert(call(math_acos_1,make_small(1),NIL)==THE_NON_VALUE && experiment.process.freason==BADARITH && errno==EDOM);experiment.forced_errno=0;
    assert(experiment.process.mbuf_sz==before+FLOAT_SIZE_OBJECT);experiment.process.freason=EXC_NULL;expect(math_sqrt_1,make_small(4),NIL,2.0,0);
    floating_state(0,0x11);expect(math_sqrt_1,make_small(4),NIL,2.0,0);assert(control()==0 && (status()&0x11)==0x11);floating_state(0,0);
}
static void *worker(void *payload)
{
    assert(control()==0 && status()==0);if(CASE==548 || CASE==549)experiment.peer=ethr_get_ts_event();ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0 && control()==0 && status()==0);
    Process *p=&experiment.process;erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);experiment.armed=CASE==548;
    if(CASE==550)legacy_control();else {expect(math_sqrt_1,make_small(4),NIL,2.0,0);checks();}
    errno=EDOM;if(CASE==549){floating_state(0,0x11);capture();erts_thr_fatal_error(ENOTSUP,"retain math BIF worker");}
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);return payload;
}
int main(void)
{
    if(CASE!=545 && CASE!=550)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();erts_knytos_init_trace_metadata();erts_knytos_init_code_lifecycle(64);
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0 && erts_knytos_trace_metadata_snapshot(&experiment.trace)==0 && erts_knytos_process_core_snapshot(&experiment.process_index)==0 && erts_knytos_code_lifecycle_snapshot(&experiment.lifecycle)==0);


    assert(control()==0);Process *p=&experiment.process;erts_init_empty_process(p);p->heap=p->htop=experiment.process_heap;p->stop=p->hend=experiment.process_heap+1;p->heap_sz=1;p->high_water=p->heap;
    erts_factory_static_init(&experiment.factory,experiment.input_heap,1024,&experiment.input_off_heap);build();erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    experiment.armed=CASE==546;if(CASE==546){(void)call(math_sqrt_1,make_small(4),NIL);__real_abort();}
    if(CASE==547){expect(math_cos_1,make_small(0),NIL,1.0,0);experiment.armed=1;(void)call(math_pow_2,make_small(2),make_small(3));__real_abort();}
    if(CASE==550)legacy_control();else checks();erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    floating_state(0,0);assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    floating_state(UINT64_C(1)<<22,0x10);errno=E2BIG;ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);experiment.joined=1;assert(control()==(UINT64_C(1)<<22) && status()==0x10 && errno==E2BIG);floating_state(0,0);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    assert(!experiment.input_off_heap.first && experiment.factory.hp==experiment.saved_hp && (checksum(experiment.input_heap,sizeof(experiment.input_heap))^checksum(experiment.args,sizeof(experiment.args)))==experiment.input_hash);
    assert(checksum(vectors,sizeof(vectors))==experiment.table_hash);
    for(ErlHeapFragment *f=p->mbuf;f;f=f->next)assert(!f->off_heap.first && !f->off_heap.overhead);assert(!p->off_heap.first && !p->wrt_bins && !erts_atomic_read_nob(&p->psd));
    p->heap=p->htop=p->stop=p->hend=p->high_water=NULL;p->heap_sz=0;erts_cleanup_empty_process(p);unchanged();assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    const char *message=CASE==550 ? "ERTS MATH original errno control retains finite underflow float after ERANGE rejection and exact join PASS" : "ERTS MATH BIFS actual 24 functions numeric oracles integers subnormals signed zero error prefixes errno FP isolation worker and exact join PASS";
    const char *id=CASE==550 ? "erts.math.control" : "erts.math.bifs";uint32_t truncated=99;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,id,strlen(id),message,strlen(message),&truncated)==KNYTOS_OK && !truncated);return 0;
}
