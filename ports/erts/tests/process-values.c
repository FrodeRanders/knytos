/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdlib.h>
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
#include "erl_trace.h"
#include "beam_bp.h"
#include "hash.h"
#include "bif.h"
#include "erl_process_dict.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 470
#endif
enum { INITIAL=1,GROW,SHRINK,COPY,FRAGMENT,PUT_GC,GROW_GC,WORKER_RETAIN };
static struct {
    int argc,armed,phase,joined;
    Process process; /* Actual upstream unpublished pseudo-process. */
    Eterm heap[32768],copy_heap[32768],input_heap[512];
    Eterm composite,copy,enumerated,keys;
    ErlOffHeap copy_off_heap;
    ErtsHeapFactory copy_factory;
    struct erts_knytos_process_snapshot process_index;
    struct value_view {
        uintptr_t dictionary,fragments,htop,stop;
        unsigned range,capacity,split,mask;
        uint64_t elements,heap_hash,dict_hash,fragment_hash;
    } view;
    struct erts_knytos_trace_snapshot trace;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_bif_snapshot bifs;
    struct erts_knytos_atom_snapshot atoms;
    struct erts_knytos_foundation_snapshot foundation;
    struct erts_knytos_table_snapshot tables;
    struct erts_knytos_progress_snapshot progress;
    struct erts_knytos_code_snapshot code;
    struct erts_knytos_post_snapshot post;
    struct erts_knytos_scheduler_snapshot layout;
    struct erts_knytos_code_storage_snapshot storage;
    ErtsPollSet *set;ErtsSysFdType timer;
    ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
} experiment;


static uint64_t checksum(const void *p,size_t size)
{
    const unsigned char *b=p;uint64_t h=UINT64_C(14695981039346656037);
    for(size_t i=0;i<size;++i)h=(h^b[i])*UINT64_C(1099511628211);
    return h;
}
static struct value_view observe(void)
{
    Process *p=&experiment.process;struct value_view v={0};
    v.dictionary=(uintptr_t)p->dictionary;v.fragments=(uintptr_t)p->mbuf;
    v.htop=(uintptr_t)p->htop;v.stop=(uintptr_t)p->stop;
    v.heap_hash=checksum(experiment.heap,sizeof(experiment.heap));
    if(p->dictionary) {
        ProcDict *d=p->dictionary;v.range=d->usedSlots;v.capacity=d->arraySize;
        v.split=d->splitPosition;v.mask=d->sizeMask;v.elements=d->numElements;
        v.dict_hash=checksum(d,offsetof(ProcDict,data)+d->arraySize*sizeof(Eterm));
    }
    for(ErlHeapFragment *f=p->mbuf;f;f=f->next)
        v.fragment_hash^=checksum(f->mem,f->used_size*sizeof(Eterm));
    return v;
}
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    experiment.view=observe();
}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__real_erts_sys_realloc(ErtsAlcType_t,void*,void*,Uint);
void *__wrap_erts_sys_realloc(ErtsAlcType_t,void*,void*,Uint);
void *__real_erts_alcu_realloc_ts(ErtsAlcType_t,void*,void*,Uint);
void *__wrap_erts_alcu_realloc_ts(ErtsAlcType_t,void*,void*,Uint);
_Noreturn void __real_erts_thr_fatal_error(int,const char*);
_Noreturn void __wrap_erts_thr_fatal_error(int,const char*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject(ErtsAlcType_t type,int reallocating)
{
    if(experiment.armed && ((CASE==471 && !reallocating && type==ERTS_ALC_T_PROC_DICT)
        || ((CASE==472 || CASE==473 || CASE==479) && reallocating && type==ERTS_ALC_T_PROC_DICT)
        || (CASE==474 && type==ERTS_ALC_T_TMP && experiment.phase==COPY)
        || (CASE==475 && type==ERTS_ALC_T_HEAP_FRAG && experiment.phase==FRAGMENT))) {
        capture();errno=ENOMEM;return 1;
    }
    return 0;
}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint size)
{if(reject(type,0))return NULL;return __real_erts_sys_alloc(type,extra,size);}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint size)
{if(reject(type,0))return NULL;return __real_erts_alcu_alloc_ts(type,extra,size);}
void *__wrap_erts_sys_realloc(ErtsAlcType_t type,void *extra,void *pointer,Uint size)
{if(reject(type,1))return NULL;return __real_erts_sys_realloc(type,extra,pointer,size);}
void *__wrap_erts_alcu_realloc_ts(ErtsAlcType_t type,void *extra,void *pointer,Uint size)
{if(reject(type,1))return NULL;return __real_erts_alcu_realloc_ts(type,extra,pointer,size);}
_Noreturn void __wrap_erts_thr_fatal_error(int error,const char *what)
{
    if((CASE==476 || CASE==477) && !strcmp(what,"collect native process dictionary")) {
        assert(error==ENOTSUP);capture();
    }
    __real_erts_thr_fatal_error(error,what);
}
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
    static int observing;if(observing++ || CASE==470)__real_abort();
    struct knytos_allocation_stats stats;assert(knytos_allocation_stats(&stats)==KNYTOS_OK);
    assert(stats.blocks==experiment.retained.blocks && stats.requested_bytes==experiment.retained.requested_bytes);
    struct value_view v=observe();assert(!memcmp(&v,&experiment.view,sizeof(v)));
    assert(experiment.process.common.id==ERTS_INVALID_PID && !erts_ptab_count(&erts_proc));
    if(CASE==478 || CASE==479)assert(!knytos_thread_is_startup() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    else unchanged();
    if(CASE==471)assert(!v.dictionary);
    if(CASE==476)assert(v.dictionary && !v.elements && v.htop==v.stop);
    if(CASE==477)assert(v.elements==8 && v.htop==v.stop);
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==478 || CASE==479) ? EINVAL : EAGAIN));
    static const char message[]="ERTS PROCESS VALUES terminal rejection retains pseudo process dictionary heap fragments locks copy regions worker borrow and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS PROCESS VALUES unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static Eterm put(Eterm key,Eterm value)
{Eterm args[2]={key,value};return put_2(&experiment.process,args,NULL);}
static Eterm erase(Eterm key)
{Eterm args[1]={key};return erase_1(&experiment.process,args,NULL);}
static void insert(unsigned count,unsigned stride)
{
    for(unsigned i=0;i<count;++i)assert(put(make_small(i*stride),make_small(1000+i))==am_undefined);
}
static unsigned list_count(Eterm list)
{
    unsigned n=0;for(;is_list(list);list=CDR(list_val(list)))++n;
    assert(list==NIL);return n;
}
static void verify_values(void)
{
    Process *p=&experiment.process;
    for(unsigned i=0;i<6;++i) {
        Eterm key=make_small(250+i),expected=make_small(1250+i);
        assert(erts_pd_hash_get(p,key)==expected);
        assert(erts_pd_hash_get_with_hx(p,erts_pd_make_hx(key),key)==expected);
    }
    assert(erts_pd_hash_get(p,experiment.composite)==am_ok);
    assert(erts_pd_hash_get(p,am_error)==am_undefined);
    assert(list_count(experiment.copy)==7 && list_count(experiment.keys)==7 && list_count(experiment.enumerated)==7);
}
static void helpers(void)
{
    Process *p=&experiment.process;Eterm list=NIL;
    for(unsigned i=0;i<100;++i)list=CONS(experiment.input_heap+2*i,make_small(i),list);
    Eterm args[2]={list,make_small(0)};p->fcalls=1;
    assert(erts_trapping_length_1(p,args)==THE_NON_VALUE && p->freason==TRAP && args[1]==make_small(16));
    p->fcalls=100;p->freason=EXC_NULL;
    assert(erts_trapping_length_1(p,args)==make_small(100));
    Eterm bad[2]={am_ok,make_small(0)};p->fcalls=100;
    assert(erts_trapping_length_1(p,bad)==THE_NON_VALUE && p->freason==BADARG);
    assert(erl_is_function(p,am_ok,make_small(1))==am_false);
    assert(erl_is_function(p,am_ok,make_small(-1))==THE_NON_VALUE && p->freason==BADARG);
    p->freason=EXC_NULL;p->fvalue=NIL;
}
static void *worker(void *payload)
{
    if(CASE==478 || CASE==479)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    Process *p=&experiment.process;erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    if(CASE==478){capture();erts_thr_fatal_error(ENOTSUP,"retain pseudo process worker");}
    if(CASE==479){experiment.armed=1;experiment.phase=GROW;insert(32,64);__real_abort();}
    verify_values();assert(put(experiment.composite,am_true)==am_ok);
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);return payload;
}
int main(void)
{
    if(CASE!=470)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();erts_knytos_init_trace_metadata();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0 && erts_knytos_trace_metadata_snapshot(&experiment.trace)==0 && erts_knytos_process_core_snapshot(&experiment.process_index)==0);
    Process *p=&experiment.process;erts_init_empty_process(p);
    assert(p->common.id==ERTS_INVALID_PID && !p->dictionary && !p->heap && !p->mbuf && !p->scheduler_data && !p->off_heap.first && !erts_ptab_count(&erts_proc));
    p->heap=p->htop=experiment.heap;p->stop=p->hend=experiment.heap+32768;p->heap_sz=32768;p->high_water=p->heap;
    erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    experiment.composite=TUPLE2(experiment.input_heap+220,am_ok,make_small(17));
    if(CASE==471){experiment.phase=INITIAL;experiment.armed=1;(void)put(am_ok,am_true);__real_abort();}
    if(CASE==472){experiment.phase=GROW;experiment.armed=1;insert(256,1);__real_abort();}
    if(CASE==476){experiment.phase=PUT_GC;p->stop=p->htop;(void)put(am_ok,am_true);__real_abort();}
    if(CASE==477){experiment.phase=GROW_GC;insert(7,64);p->stop=p->htop+5;(void)put(make_small(448),make_small(1007));__real_abort();}
    if(CASE!=479) {
        insert(32,64);unsigned lists=0;
        for(unsigned i=0;i<p->dictionary->usedSlots;++i)lists+=is_list(p->dictionary->data[i]);
        assert(lists>0);erts_erase_dicts(p);assert(!p->dictionary);
        insert(256,1);unsigned before=p->dictionary->usedSlots,capacity=p->dictionary->arraySize;
        experiment.phase=SHRINK;experiment.armed=CASE==473;
        for(unsigned i=0;i<250;++i)assert(erase(make_small(i))==make_small(1000+i));
        assert(p->dictionary->usedSlots<before && p->dictionary->arraySize<capacity && p->dictionary->numElements==6);
        assert(put(experiment.composite,am_ok)==am_undefined);
        erts_factory_static_init(&experiment.copy_factory,experiment.copy_heap,32768,&experiment.copy_off_heap);
        experiment.phase=COPY;experiment.armed=CASE==474;
        experiment.copy=erts_dictionary_copy(&experiment.copy_factory,p->dictionary,13);
        experiment.phase=FRAGMENT;experiment.armed=CASE==475;p->stop=p->htop;
        experiment.keys=get_keys_0(p,NULL,NULL);experiment.enumerated=get_0(p,NULL,NULL);
        assert(p->mbuf && p->mbuf->next && !p->off_heap.first && !experiment.copy_off_heap.first);
        helpers();verify_values();
    }
    experiment.armed=0;erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);experiment.joined=1;
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    assert(erts_pd_hash_get(p,experiment.composite)==am_true);
    erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);erts_erase_dicts(p);assert(!p->dictionary);
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    experiment.keys=experiment.enumerated=NIL;
    p->heap=p->htop=p->stop=p->hend=p->high_water=NULL;p->heap_sz=0;
    erts_cleanup_empty_process(p);assert(!p->mbuf && !p->off_heap.first && !p->wrt_bins);
    unchanged();assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    static const char message[]="ERTS PROCESS VALUES actual pseudo process dictionary growth shrink collision copy BIF budgets heap fragments worker handoff and cleanup PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.process.values",19,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
