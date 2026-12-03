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
#define CASE 496
#endif
static struct {
    int argc,armed,joined,gate_observed,reds;
    Process process; /* Actual upstream unpublished pseudo-process owns its fragments. */
    Eterm heap[2048],registers[255]; /* Borrowed by that process only while attached. */
    Eterm tuple,fragment;
    struct erts_knytos_process_snapshot process_index;
    struct erts_knytos_trace_snapshot trace;
    struct value_view {
        uintptr_t htop,stop,fragments,registers;
        uint64_t heap_hash,register_hash,fragment_hash;
        Eterm fvalue,ftrace;unsigned freason,arity;int reds;
    } view;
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
    Process *p=&experiment.process;struct value_view v;memset(&v,0,sizeof(v));
    v.htop=(uintptr_t)p->htop;v.stop=(uintptr_t)p->stop;v.fragments=(uintptr_t)p->mbuf;v.registers=(uintptr_t)p->arg_reg;
    v.heap_hash=checksum(experiment.heap,sizeof(experiment.heap));v.register_hash=checksum(experiment.registers,sizeof(experiment.registers));
    v.fvalue=p->fvalue;v.ftrace=p->ftrace;v.freason=p->freason;v.arity=p->arity;v.reds=experiment.reds;
    for(ErlHeapFragment *f=p->mbuf;f;f=f->next)v.fragment_hash^=checksum(f->mem,f->used_size*sizeof(Eterm));
    return v;
}
static void capture(void)
{assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);experiment.view=observe();}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
_Noreturn void __real_erts_thr_fatal_error(int,const char*);
_Noreturn void __wrap_erts_thr_fatal_error(int,const char*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject(ErtsAlcType_t type)
{if(experiment.armed && type==ERTS_ALC_T_HEAP_FRAG){capture();errno=ENOMEM;return 1;}return 0;}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint size)
{if(reject(type))return NULL;return __real_erts_sys_alloc(type,extra,size);}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint size)
{if(reject(type))return NULL;return __real_erts_alcu_alloc_ts(type,extra,size);}
_Noreturn void __wrap_erts_thr_fatal_error(int error,const char *what)
{
    const char *expected=(CASE==498 || CASE==501) ? "block native literal release" :
        CASE==499 ? "collect native code literals" : CASE==500 ? "initialize native code lifecycle" : "retain literal scan worker";
    if(!strcmp(what,expected)){assert(error==ENOTSUP);experiment.gate_observed=1;}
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
    static int observing;if(observing++ || CASE==496)__real_abort();
    struct knytos_allocation_stats stats;assert(knytos_allocation_stats(&stats)==KNYTOS_OK);
    assert(stats.blocks==experiment.retained.blocks && stats.requested_bytes==experiment.retained.requested_bytes);
    struct value_view v=observe();assert(!memcmp(&v,&experiment.view,sizeof(v)));
    assert(experiment.process.common.id==ERTS_INVALID_PID && !erts_ptab_count(&erts_proc) && !BeamOpsAreInitialized());
    if(CASE!=497)assert(experiment.gate_observed);
    if(CASE==501 || CASE==502)assert(!knytos_thread_is_startup() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    else unchanged();
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==501 || CASE==502) ? EINVAL : EAGAIN));
    static const char message[]="ERTS LITERAL SCAN terminal rejection retains real pseudo-process heap fragments register borrow reductions and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS LITERAL SCAN unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static int scan(void)
{
    int reds=7;
    int result=erts_check_copy_literals_gc_need(&experiment.process,&reds,(char*)tuple_val(ERTS_GLOBAL_LIT_EMPTY_TUPLE),sizeof(Eterm));
    assert(reds>7 && reds<=7+erts_check_copy_literals_gc_need_max_reds(&experiment.process));return result;
}
static void missing_module(void)
{int reds=7;assert(erts_check_process_code(&experiment.process,am_erlang,&reds,0)==am_false && reds==8);}
static void *worker(void *payload)
{
    if(CASE==501 || CASE==502)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    Process *p=&experiment.process;erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    assert(scan()==1);missing_module();
    if(CASE==501){capture();(void)erts_block_release_literal_area();__real_abort();}
    if(CASE==502){capture();erts_thr_fatal_error(ENOTSUP,"retain literal scan worker");}
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);return payload;
}
int main(void)
{
    if(CASE!=496)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();erts_knytos_init_trace_metadata();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0 && erts_knytos_trace_metadata_snapshot(&experiment.trace)==0 && erts_knytos_process_core_snapshot(&experiment.process_index)==0);
    Process *p=&experiment.process;erts_init_empty_process(p);erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    assert(!p->heap && !p->htop && !p->hend && !p->stop && !p->old_heap && !p->old_htop && !p->arg_reg && !p->arity);
    assert(erts_check_copy_literals_gc_need_max_reds(p)==1 && scan()==0);missing_module();
    p->fvalue=p->ftrace=ERTS_GLOBAL_LIT_EMPTY_TUPLE;p->freason=BADARG;
    assert(scan()==0 && p->fvalue==NIL && p->ftrace==NIL && p->freason==EXC_NULL);
    p->heap=p->htop=experiment.heap;p->stop=p->hend=experiment.heap+2048;p->heap_sz=2048;p->high_water=p->heap;
    Eterm args[3]={make_small(399),am_ok,NIL};experiment.tuple=make_tuple_2(p,args,NULL);
    assert(is_tuple(experiment.tuple) && tuple_val(experiment.tuple)==experiment.heap && p->htop==p->heap+400 && scan()==0);
    tuple_val(experiment.tuple)[1]=ERTS_GLOBAL_LIT_EMPTY_TUPLE;assert(scan()==1);
    tuple_val(experiment.tuple)[1]=am_ok;assert(scan()==0);
    /* Borrow a real argument vector on the unpublished process. No managed
     * register publication or scheduler state is fabricated. */
    for(unsigned i=0;i<255;++i)experiment.registers[i]=am_ok;
    p->arg_reg=experiment.registers;p->arity=255;
    assert(erts_check_copy_literals_gc_need_max_reds(p)==2);
    int reds=7;assert(!erts_check_copy_literals_gc_need(p,&reds,(char*)tuple_val(ERTS_GLOBAL_LIT_EMPTY_TUPLE),sizeof(Eterm)) && reds==9);
    experiment.registers[254]=ERTS_GLOBAL_LIT_EMPTY_TUPLE;assert(scan()==1);
    p->arity=0;p->arg_reg=NULL;
    experiment.armed=CASE==497;Eterm *fragment=erts_heap_alloc(p,4,0);experiment.armed=0;
    experiment.fragment=TUPLE3(fragment,am_ok,ERTS_GLOBAL_LIT_EMPTY_TUPLE,make_small(1));assert(scan()==1);
    fragment[2]=am_ok;assert(scan()==0);fragment[2]=ERTS_GLOBAL_LIT_EMPTY_TUPLE;assert(scan()==1);
    assert(p->mbuf && p->mbuf_sz==4 && !p->off_heap.first && !p->wrt_bins && !p->dictionary && !p->msg_frag);
    for(ErlHeapFragment *f=p->mbuf;f;f=f->next)assert(!f->off_heap.first && !f->off_heap.overhead);
    experiment.reds=7;
    if(CASE==498){capture();(void)erts_block_release_literal_area();__real_abort();}
    if(CASE==499){capture();(void)erts_copy_literals_gc(p,&experiment.reds,0);__real_abort();}
    if(CASE==500){capture();erts_beam_bif_load_init(64);__real_abort();}
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);experiment.joined=1;
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);assert(scan()==1);erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    p->heap=p->htop=p->stop=p->hend=p->high_water=NULL;p->heap_sz=0;
    erts_cleanup_empty_process(p);assert(!p->mbuf && !p->off_heap.first && !p->wrt_bins);
    unchanged();assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    const char *message="ERTS LITERAL SCAN actual empty spans exception clearing heap fragment register scans reduction bound missing module worker borrow and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.literal.scan",17,message,strlen(message),&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
