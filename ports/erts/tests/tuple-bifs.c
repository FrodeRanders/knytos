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
#define CASE 480
#endif
static struct {
    int argc,armed,joined,gate_observed;
    Process process; /* Actual upstream unpublished pseudo-process. */
    Eterm heap[2048],copy_heap[4096],input_heap[512];
    Eterm tuple,updated,list,roundtrip,copy,override,improper;
    Export trap; /* Uninitialized caller-owned storage; guard must not touch it. */
    Uint memory_baseline,fragment_bytes;
    ErlOffHeap copy_off_heap;
    ErtsHeapFactory copy_factory;
    struct erts_knytos_process_snapshot process_index;
    struct value_view {
        uintptr_t dictionary,fragments,htop,stop;
        unsigned range,capacity,split,mask;
        uint64_t elements,heap_hash,dict_hash,fragment_hash,copy_hash,trap_hash,memory;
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
    v.copy_hash=checksum(experiment.copy_heap,sizeof(experiment.copy_heap));
    v.trap_hash=checksum(&experiment.trap,sizeof(experiment.trap));
    v.memory=erts_process_memory(p,0);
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
_Noreturn void __real_erts_thr_fatal_error(int,const char*);
_Noreturn void __wrap_erts_thr_fatal_error(int,const char*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject(ErtsAlcType_t type)
{
    if(experiment.armed && type==ERTS_ALC_T_HEAP_FRAG) {capture();errno=ENOMEM;return 1;}
    return 0;
}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint size)
{if(reject(type))return NULL;return __real_erts_sys_alloc(type,extra,size);}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint size)
{if(reject(type))return NULL;return __real_erts_alcu_alloc_ts(type,extra,size);}
_Noreturn void __wrap_erts_thr_fatal_error(int error,const char *what)
{
    if(CASE==484 && !strcmp(what,"account native signals in transit")) {
        assert(error==ENOTSUP);experiment.gate_observed=1;
    }
    if((CASE==485 || CASE==487) && !strcmp(what,"initialize native trap before opcodes")) {
        assert(error==ENOTSUP);experiment.gate_observed=1;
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
    static int observing;if(observing++ || CASE==480)__real_abort();
    struct knytos_allocation_stats stats;assert(knytos_allocation_stats(&stats)==KNYTOS_OK);
    assert(stats.blocks==experiment.retained.blocks && stats.requested_bytes==experiment.retained.requested_bytes);
    struct value_view v=observe();assert(!memcmp(&v,&experiment.view,sizeof(v)));
    assert(experiment.process.common.id==ERTS_INVALID_PID && !erts_ptab_count(&erts_proc) && !BeamOpsAreInitialized());
    if(CASE==484 || CASE==485 || CASE==487)assert(experiment.gate_observed);
    if(CASE==486 || CASE==487)assert(!knytos_thread_is_startup() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    else unchanged();
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==486 || CASE==487) ? EINVAL : EAGAIN));
    static const char message[]="ERTS TUPLE BIFS terminal rejection retains input tuples dictionary copies fragment chain trap storage worker borrow and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS TUPLE BIFS unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static Eterm call(Eterm (*fn)(BIF_ALIST),Eterm a,Eterm b,Eterm c)
{Eterm args[3]={a,b,c};return fn(&experiment.process,args,NULL);}
static void tuple_is(Eterm tuple,unsigned count,const Eterm *expected)
{
    assert(is_tuple(tuple));Eterm *p=tuple_val(tuple);assert(arityval(p[0])==count);
    for(unsigned i=0;i<count;++i)assert(p[i+1]==expected[i]);
}
static void list_is(Eterm list,unsigned count,const Eterm *expected)
{
    for(unsigned i=0;i<count;++i) {assert(is_list(list));Eterm *p=list_val(list);assert(CAR(p)==expected[i]);list=CDR(p);}
    assert(list==NIL);
}
static Uint dictionary_bytes(void)
{
    ProcDict *d=experiment.process.dictionary;
    return d ? offsetof(ProcDict,data)+d->arraySize*sizeof(Eterm) : 0;
}
static void memory_is_current(void)
{
    Process *p=&experiment.process;
    assert(erts_process_memory(p,0)==sizeof(Process)+2048*sizeof(Eterm)+dictionary_bytes()+p->mbuf_sz*sizeof(Eterm));
}
static void verify_copy(void)
{
    unsigned seen=0;Eterm list=experiment.copy;
    Eterm expected[3]={am_ok,am_ok,am_ok};
    while(is_list(list)) {
        Eterm *cell=list_val(list),pair=CAR(cell);assert(is_tuple(pair));
        Eterm *kv=tuple_val(pair);assert(arityval(kv[0])==2);
        if(kv[1]==am_ok) {
            assert(!(seen&1) && kv[2]!=experiment.tuple);tuple_is(kv[2],3,expected);seen|=1;
        } else {
            assert(!(seen&2) && kv[1]!=experiment.tuple && kv[2]==am_true);tuple_is(kv[1],3,expected);seen|=2;
        }
        list=CDR(cell);
    }
    assert(list==NIL && seen==3);
}
static void vectors(void)
{
    Eterm all_ok[3]={am_ok,am_ok,am_ok},changed[3]={am_ok,make_small(9),am_ok};
    experiment.tuple=call(make_tuple_2,make_small(3),am_ok,NIL);tuple_is(experiment.tuple,3,all_ok);
    experiment.updated=call(setelement_3,make_small(2),experiment.tuple,make_small(9));
    assert(experiment.updated!=experiment.tuple);tuple_is(experiment.updated,3,changed);tuple_is(experiment.tuple,3,all_ok);
    assert(call(element_2,make_small(2),experiment.updated,NIL)==make_small(9));
    assert(call(tuple_size_1,experiment.updated,NIL,NIL)==make_small(3));
    Eterm appended[4]={am_ok,make_small(9),am_ok,am_error};tuple_is(call(append_element_2,experiment.updated,am_error,NIL),4,appended);
    Eterm front[4]={am_false,am_ok,make_small(9),am_ok};tuple_is(call(insert_element_3,make_small(1),experiment.updated,am_false),4,front);
    Eterm tail[4]={am_ok,make_small(9),am_ok,am_false};tuple_is(call(insert_element_3,make_small(4),experiment.updated,am_false),4,tail);
    Eterm deleted[2]={am_ok,am_ok};tuple_is(call(delete_element_2,make_small(2),experiment.updated,NIL),2,deleted);
    Eterm one=call(make_tuple_2,make_small(1),am_ok,NIL),empty=call(make_tuple_2,make_small(0),am_error,NIL);
    assert(empty==ERTS_GLOBAL_LIT_EMPTY_TUPLE && call(delete_element_2,make_small(1),one,NIL)==empty);
    assert(call(list_to_tuple_1,NIL,NIL,NIL)==empty && call(tuple_to_list_1,empty,NIL,NIL)==NIL);
    experiment.list=call(tuple_to_list_1,experiment.updated,NIL,NIL);list_is(experiment.list,3,changed);
    experiment.roundtrip=call(list_to_tuple_1,experiment.list,NIL,NIL);tuple_is(experiment.roundtrip,3,changed);
    assert(experiment.roundtrip!=experiment.updated);
    Eterm *input=experiment.input_heap;
    Eterm first=TUPLE2(input,make_small(1),am_true),last=TUPLE2(input+3,make_small(3),am_false);
    Eterm end=CONS(input+6,last,NIL);experiment.override=CONS(input+8,first,end);
    Eterm overrides[3]={am_true,make_small(0),am_false};tuple_is(call(make_tuple_3,make_small(3),make_small(0),experiment.override),3,overrides);
    experiment.improper=CONS(input+10,make_small(1),am_error);
    assert(call(list_to_tuple_1,experiment.improper,NIL,NIL)==THE_NON_VALUE && experiment.process.freason==BADARG);
    assert(call(tuple_to_list_1,am_error,NIL,NIL)==THE_NON_VALUE && experiment.process.freason==BADARG);
    assert(call(element_2,make_small(0),experiment.tuple,NIL)==THE_NON_VALUE && experiment.process.freason==BADARG);
    assert(call(setelement_3,make_small(4),experiment.tuple,am_false)==THE_NON_VALUE && experiment.process.freason==BADARG);
    assert(call(make_tuple_2,make_small(-1),am_ok,NIL)==THE_NON_VALUE && experiment.process.freason==BADARG);
    assert(call(insert_element_3,make_small(5),experiment.tuple,am_false)==THE_NON_VALUE && experiment.process.freason==BADARG);
    assert(call(delete_element_2,make_small(0),experiment.tuple,NIL)==THE_NON_VALUE && experiment.process.freason==BADARG);
    tuple_is(experiment.tuple,3,all_ok);
    experiment.process.freason=EXC_NULL;
}
static void trap_attempt(void)
{erts_init_trap_export(&experiment.trap,am_erlang,am_put,2,put_2);__real_abort();}
static void *worker(void *payload)
{
    if(CASE==486 || CASE==487)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    Process *p=&experiment.process;erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    if(CASE==486){capture();erts_thr_fatal_error(ENOTSUP,"retain tuple worker");}
    if(CASE==487){capture();trap_attempt();}
    verify_copy();memory_is_current();
    assert(call(put_2,am_ok,am_false,NIL)==experiment.tuple);verify_copy();memory_is_current();
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);return payload;
}
int main(void)
{
    if(CASE!=480)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();erts_knytos_init_trace_metadata();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0 && erts_knytos_trace_metadata_snapshot(&experiment.trace)==0 && erts_knytos_process_core_snapshot(&experiment.process_index)==0);
    Process *p=&experiment.process;erts_init_empty_process(p);memset(&experiment.trap,0xa5,sizeof(experiment.trap));
    assert(!BeamOpsAreInitialized() && p->common.id==ERTS_INVALID_PID && !p->dictionary && !p->heap && !p->mbuf && !p->scheduler_data && !erts_ptab_count(&erts_proc));
    assert(erts_process_memory(p,0)==sizeof(Process));
    p->heap=p->htop=experiment.heap;p->stop=p->hend=experiment.heap+2048;p->heap_sz=2048;p->high_water=p->heap;
    erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);memory_is_current();
    vectors();
    assert(call(self_0,NIL,NIL,NIL)==ERTS_INVALID_PID && call(group_leader_0,NIL,NIL,NIL)==ERTS_INVALID_PID);
    assert(call(put_2,am_ok,experiment.tuple,NIL)==am_undefined && call(put_2,experiment.tuple,am_true,NIL)==am_undefined);
    erts_factory_static_init(&experiment.copy_factory,experiment.copy_heap,4096,&experiment.copy_off_heap);
    experiment.copy=erts_dictionary_copy(&experiment.copy_factory,p->dictionary,9);verify_copy();memory_is_current();
    experiment.memory_baseline=erts_process_memory(p,0);p->stop=p->htop;
    experiment.armed=CASE==481;Eterm fragment=call(make_tuple_2,make_small(3),am_ok,NIL);
    Eterm all_ok[3]={am_ok,am_ok,am_ok};tuple_is(fragment,3,all_ok);
    assert(erts_process_memory(p,0)==experiment.memory_baseline+4*sizeof(Eterm));
    experiment.armed=CASE==482;Eterm changed=call(setelement_3,make_small(1),fragment,am_true);
    Eterm expected[3]={am_true,am_ok,am_ok};tuple_is(changed,3,expected);tuple_is(fragment,3,all_ok);
    experiment.armed=CASE==483;Eterm round=call(list_to_tuple_1,experiment.list,NIL,NIL);
    Eterm expected_round[3]={am_ok,make_small(9),am_ok};tuple_is(round,3,expected_round);
    experiment.armed=0;Uint before=erts_process_memory(p,0);ErlHeapFragment *accepted=p->mbuf;
    Eterm bad_pair=TUPLE2(experiment.input_heap+16,make_small(4),am_error),bad_list=CONS(experiment.input_heap+19,bad_pair,NIL);
    assert(call(make_tuple_3,make_small(3),am_ok,bad_list)==THE_NON_VALUE && p->freason==BADARG);
    assert(p->mbuf!=accepted && p->mbuf->next==accepted && erts_process_memory(p,0)==before+4*sizeof(Eterm));
    p->freason=EXC_NULL;memory_is_current();verify_copy();
    for(ErlHeapFragment *f=p->mbuf;f;f=f->next)assert(!f->off_heap.first && !f->off_heap.overhead);
    assert(!p->off_heap.first && !p->wrt_bins && !experiment.copy_off_heap.first);
    experiment.fragment_bytes=p->mbuf_sz*sizeof(Eterm);
    if(CASE==484){capture();(void)erts_process_memory(p,1);__real_abort();}
    if(CASE==485){capture();trap_attempt();}
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);experiment.joined=1;
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    verify_copy();assert(erts_pd_hash_get(p,am_ok)==am_false);memory_is_current();
    erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);erts_erase_dicts(p);memory_is_current();
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    experiment.list=experiment.roundtrip=experiment.copy=NIL;
    p->heap=p->htop=p->stop=p->hend=p->high_water=NULL;p->heap_sz=0;
    erts_cleanup_empty_process(p);assert(!p->mbuf && !p->off_heap.first && !p->wrt_bins);
    unchanged();assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    char message[240];int length=snprintf(message,sizeof(message),"ERTS TUPLE BIFS actual conversions updates copy oracle memory accounting fragments worker handoff and cleanup PASS baseline_bytes=%llu fragment_bytes=%llu",(unsigned long long)experiment.memory_baseline,(unsigned long long)experiment.fragment_bytes);
    assert(length>0 && (size_t)length<sizeof(message));
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.bif.tuples",15,message,(size_t)length,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
