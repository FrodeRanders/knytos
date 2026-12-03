/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
#include <limits.h>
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
#include "erl_process_dict.h"
#include "erl_nfunc_sched.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 518
#endif
extern ErtsNativeFunc *erts_original_new_proc_nfunc(Process*,int);
static struct {
    int argc,armed,joined;unsigned wrapper_allocations,wrapper_frees,psd_allocations,psd_frees;
    Process process;
    struct witness {void *pointer;Uint bytes;} live[4]; /* Borrowed observations, never release authority. */
    struct erts_knytos_process_snapshot process_index;
    struct erts_knytos_trace_snapshot trace;
    struct erts_knytos_code_lifecycle_snapshot lifecycle;
    struct view {uintptr_t psd,wrapper,instruction,current;uint64_t psd_hash,wrapper_hash;unsigned live,arity,reason,allocations,frees;} view;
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
static uint64_t checksum(const void *p,size_t bytes)
{const byte *b=p;uint64_t h=UINT64_C(14695981039346656037);for(size_t i=0;i<bytes;++i)h=(h^b[i])*UINT64_C(1099511628211);return h;}
static struct view observe(void)
{
    Process *p=&experiment.process;struct view v;memset(&v,0,sizeof(v));
    ErtsPSD *psd=(ErtsPSD*)erts_atomic_read_nob(&p->psd);
    v.psd=(uintptr_t)psd;v.wrapper=psd ? (uintptr_t)psd->data[ERTS_PSD_NFUNC_TRAP_WRAPPER] : 0;
    if(psd)v.psd_hash=checksum(psd,sizeof(*psd));
    for(unsigned i=0;i<4;++i)if(experiment.live[i].pointer){++v.live;v.wrapper_hash^=checksum(experiment.live[i].pointer,experiment.live[i].bytes);}
    v.instruction=(uintptr_t)p->i;v.current=(uintptr_t)p->current;v.arity=p->arity;v.reason=p->freason;
    v.allocations=experiment.wrapper_allocations;v.frees=experiment.wrapper_frees;return v;
}
static void capture(void)
{assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);experiment.view=observe();}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void __real_erts_sys_free(ErtsAlcType_t,void*,void*);
void __wrap_erts_sys_free(ErtsAlcType_t,void*,void*);
void __real_erts_alcu_free_ts(ErtsAlcType_t,void*,void*);
void __wrap_erts_alcu_free_ts(ErtsAlcType_t,void*,void*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject(ErtsAlcType_t type)
{
    if(experiment.armed && ((type==ERTS_ALC_T_NFUNC_TRAP_WRAPPER && (CASE==519 || CASE==521 || CASE==526))
        || (type==ERTS_ALC_T_PSD && CASE==520))){capture();errno=ENOMEM;return 1;}return 0;
}
static void accepted(ErtsAlcType_t type,void *pointer,Uint bytes)
{
    if(!pointer)return;
    if(type==ERTS_ALC_T_NFUNC_TRAP_WRAPPER){
        /* Poison only real accepted user bytes, leaving allocator headers alone.
         * Character-byte observation never interprets the original poison as a NIF owner. */
        memset(pointer,0xa5,bytes);++experiment.wrapper_allocations;
        for(unsigned i=0;i<4;++i)if(!experiment.live[i].pointer){experiment.live[i]=(struct witness){pointer,bytes};return;}
        __real_abort();
    }
    if(type==ERTS_ALC_T_PSD)++experiment.psd_allocations;
}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint bytes)
{if(reject(type))return NULL;void *p=__real_erts_sys_alloc(type,extra,bytes);accepted(type,p,bytes);return p;}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint bytes)
{if(reject(type))return NULL;void *p=__real_erts_alcu_alloc_ts(type,extra,bytes);accepted(type,p,bytes);return p;}
static void releasing(ErtsAlcType_t type,void *pointer)
{
    if(type==ERTS_ALC_T_NFUNC_TRAP_WRAPPER){
        assert(ERTS_PROC_GET_NFUNC_TRAP_WRAPPER(&experiment.process)!=pointer);
        for(unsigned i=0;i<4;++i)if(experiment.live[i].pointer==pointer){experiment.live[i].pointer=NULL;experiment.live[i].bytes=0;++experiment.wrapper_frees;return;}
        __real_abort();
    }
    if(type==ERTS_ALC_T_PSD){assert(!erts_atomic_read_nob(&experiment.process.psd));++experiment.psd_frees;}
}
void __wrap_erts_sys_free(ErtsAlcType_t type,void *extra,void *pointer)
{releasing(type,pointer);__real_erts_sys_free(type,extra,pointer);}
void __wrap_erts_alcu_free_ts(ErtsAlcType_t type,void *extra,void *pointer)
{releasing(type,pointer);__real_erts_alcu_free_ts(type,extra,pointer);}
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
    static int observing;if(observing++ || CASE==518 || CASE==528)__real_abort();
    struct knytos_allocation_stats stats;assert(knytos_allocation_stats(&stats)==KNYTOS_OK);
    assert(stats.blocks==experiment.retained.blocks && stats.requested_bytes==experiment.retained.requested_bytes);
    struct view v=observe();assert(!memcmp(&v,&experiment.view,sizeof(v)));
    assert(experiment.process.common.id==ERTS_INVALID_PID && !erts_ptab_count(&erts_proc) && !BeamOpsAreInitialized());
    if(CASE==519)assert(!v.live && !v.psd && !v.wrapper);
    if(CASE==520)assert(v.live==1 && !v.psd && !v.wrapper && !experiment.wrapper_frees);
    if(CASE==521 || CASE==525 || CASE==526 || CASE==527)assert(v.live==1 && v.psd && v.wrapper && experiment.wrapper_allocations==experiment.wrapper_frees+1);
    if(CASE==526 || CASE==527)assert(!knytos_thread_is_startup() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    else {unchanged();struct erts_knytos_code_lifecycle_snapshot x;assert(erts_knytos_code_lifecycle_snapshot(&x)==0 && !memcmp(&x,&experiment.lifecycle,sizeof(x)));}
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==526 || CASE==527) ? EINVAL : EAGAIN));
    static const char message[]="ERTS NFUNC terminal rejection retains real Process PSD wrapper candidate old payload main lock worker borrow and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS NFUNC unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static ErtsNativeFunc *wrapper(unsigned capacity)
{
    ErtsNativeFunc *p=ERTS_PROC_GET_NFUNC_TRAP_WRAPPER(&experiment.process);
    assert(p && p->argc==-1 && p->argv_size==(int)capacity && p->m==NULL);
    int found=0;for(unsigned i=0;i<4;++i)if(experiment.live[i].pointer==p){assert(experiment.live[i].bytes==offsetof(ErtsNativeFunc,argv)+capacity*sizeof(Eterm));found=1;}assert(found);
    Eterm sentinel=NIL,*roots=&sentinel;Uint count=99;
    assert(!erts_setup_nfunc_rootset(&experiment.process,&roots,&count) && roots==&sentinel && count==99);
    assert(!erts_check_nfunc_in_area(&experiment.process,(char*)p,offsetof(ErtsNativeFunc,argv)+capacity*sizeof(Eterm)));
    return p;
}
static void *worker(void *payload)
{
    if(CASE==526 || CASE==527)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    Process *p=&experiment.process;erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    ErtsNativeFunc *old=wrapper(8);old->argv[0]=make_small(77);
    assert(erts_get_proc_nfunc(p,4)==old && old->argv[0]==make_small(77));
    if(CASE==526)experiment.armed=1;
    (void)erts_get_proc_nfunc(p,12);experiment.armed=0;wrapper(12);
    if(CASE==527){capture();erts_thr_fatal_error(ENOTSUP,"retain native function worker");}
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);return payload;
}
int main(void)
{
    if(CASE!=518 && CASE!=528)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();erts_knytos_init_trace_metadata();erts_knytos_init_code_lifecycle(64);
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0 && erts_knytos_trace_metadata_snapshot(&experiment.trace)==0 && erts_knytos_process_core_snapshot(&experiment.process_index)==0 && erts_knytos_code_lifecycle_snapshot(&experiment.lifecycle)==0);
    Process *p=&experiment.process;erts_init_empty_process(p);erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    erts_destroy_nfunc(p);assert(!experiment.wrapper_allocations && !experiment.psd_allocations && !erts_atomic_read_nob(&p->psd));
    if(CASE==523){capture();(void)erts_new_proc_nfunc(p,MAX_ARG+1);__real_abort();}
    if(CASE==528){
        ErtsNativeFunc *original=erts_original_new_proc_nfunc(p,0);
        const byte *owner=(const byte*)original+offsetof(ErtsNativeFunc,m);
        for(unsigned i=0;i<sizeof(original->m);++i)assert(owner[i]==0xa5);
        assert(original->argc==-1 && original->argv_size==0);
        /* Only after observing the original bytes, repair this unused owner so
         * the real corrected destructor can safely consume it. */
        original->m=NULL;
    } else {
        experiment.armed=CASE==519 || CASE==520;(void)erts_get_proc_nfunc(p,0);experiment.armed=0;wrapper(0);
        if(CASE==522){capture();(void)erts_get_proc_nfunc(p,-1);__real_abort();}
        experiment.armed=CASE==521;(void)erts_get_proc_nfunc(p,3);experiment.armed=0;
        ErtsNativeFunc *three=wrapper(3);three->argv[0]=make_small(9);
        assert(erts_get_proc_nfunc(p,1)==three && three->argv[0]==make_small(9));
        (void)erts_get_proc_nfunc(p,MAX_ARG);wrapper(MAX_ARG);
        if(CASE==524){capture();(void)erts_nfunc_schedule(p,NULL,NULL,NULL,0,NULL,NULL,am_erlang,am_put,0,NULL);__real_abort();}
        if(CASE==525){capture();erts_cleanup_empty_process(p);__real_abort();}
        erts_destroy_nfunc(p);assert(!ERTS_PROC_GET_NFUNC_TRAP_WRAPPER(p));
        (void)erts_get_proc_nfunc(p,8);wrapper(8);erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
        assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
        assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
        ethr_event_set(&experiment.go);void *returned;
        assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);experiment.joined=1;
        assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
        erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);wrapper(12);
    }
    erts_destroy_nfunc(p);erts_destroy_nfunc(p);assert(!ERTS_PROC_GET_NFUNC_TRAP_WRAPPER(p) && !observe().live && experiment.wrapper_allocations==experiment.wrapper_frees);
    assert(experiment.psd_allocations==1 && !experiment.psd_frees);erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    erts_cleanup_empty_process(p);assert(!erts_atomic_read_nob(&p->psd) && experiment.psd_frees==1);
    unchanged();assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    const char *message=CASE==528 ? "ERTS NFUNC original unused owner retains allocator poison before explicit repair and real cleanup PASS" :
        "ERTS NFUNC actual zero maximum arity allocation reuse replacement root exclusion worker handoff wrapper destruction and empty PSD cleanup PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,CASE==528 ? "erts.nfunc.control" : "erts.nfunc",CASE==528 ? 18 : 10,message,strlen(message),&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
