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
#include "erl_gc.h"
#include "erl_cpu_topology.h"
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_scheduler_layout.h"
#include "erts_post_scheduler.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 315
#endif
static struct {
    int argc,armed;
    unsigned group_calls;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_post_snapshot saved;
    struct erts_knytos_progress_snapshot progress;
    struct erts_knytos_scheduler_snapshot layout;
    ErtsPollSet *set;
    ErtsSysFdType timer;
    ethr_event ready,go;
    ethr_tid tid;
    ethr_ts_event *peer;
} experiment;
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    if(knytos_thread_is_startup()) {
        assert(erts_knytos_post_scheduler_snapshot(&experiment.saved)==0);
        assert(erts_knytos_progress_snapshot(&experiment.progress)==0);
    }
}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alloc_permanent_aligned(ErtsAlcType_t,Uint,Uint);
void *__wrap_erts_alloc_permanent_aligned(ErtsAlcType_t,Uint,Uint);
int __real_ethr_mutex_init(ethr_mutex*);
int __wrap_ethr_mutex_init(ethr_mutex*);
int __real_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
static int reject_allocation(ErtsAlcType_t type)
{
    if(experiment.armed && erts_knytos_post_scheduler_phase()==2) {
        if(type==ERTS_ALC_T_CPU_GRPS_MAP) ++experiment.group_calls;
        if((CASE==322 && type==ERTS_ALC_T_CPUDATA)
           || (CASE==323 && type==ERTS_ALC_T_CPU_GRPS_MAP && experiment.group_calls==1)
           || (CASE==324 && type==ERTS_ALC_T_CPU_GRPS_MAP && experiment.group_calls==2)) {
            capture();errno=ENOMEM;return 1;
        }
    }
    return 0;
}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint size)
{
    if(reject_allocation(type)) return NULL;
    return __real_erts_sys_alloc(type,extra,size);
}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint size)
{
    if(reject_allocation(type)) return NULL;
    return __real_erts_alcu_alloc_ts(type,extra,size);
}
void *__wrap_erts_alloc_permanent_aligned(ErtsAlcType_t type,Uint size,Uint alignment)
{
    if(experiment.armed && CASE==326 && type==ERTS_ALC_T_PRE_ALLOC_DATA && erts_knytos_gc_core_phase()==4) {
        capture();erts_alloc_enomem(type,size);
    }
    return __real_erts_alloc_permanent_aligned(type,size,alignment);
}
int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    if(experiment.armed && CASE==325 && erts_knytos_gc_core_phase()==2) {capture();return ENOMEM;}
    return __real_ethr_mutex_init(mutex);
}
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *mutex,ethr_rwmutex_opt *options)
{
    if(experiment.armed && CASE==321 && erts_knytos_topology_core_phase()==1) {capture();return ENOMEM;}
    return __real_ethr_rwmutex_init_opt(mutex,options);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==315) __real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    if(CASE==317) {
        assert(!knytos_thread_is_startup() && erts_knytos_post_scheduler_ready());
        struct erts_knytos_post_snapshot value;
        assert(erts_knytos_post_scheduler_phase()==UINT_MAX && erts_knytos_post_scheduler_snapshot(&value)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    } else {
        struct erts_knytos_post_snapshot value;
        struct erts_knytos_progress_snapshot progress;
        assert(erts_knytos_post_scheduler_snapshot(&value)==0 && !memcmp(&value,&experiment.saved,sizeof(value)));
        assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
        unsigned phase=CASE==316 || CASE>=327 ? 6 : CASE<=320 ? 0 : CASE<=324 ? 2 : 3;
        assert(value.phase==phase);
        if(CASE==321) assert(value.topology_phase==1 && !value.topology_lock && !value.topology_map);
        if(CASE==322) assert(value.topology_phase==2 && value.topology_lock && !value.topology_map);
        if(CASE==323) assert(value.topology_phase==4 && value.topology_map && !value.callback_blocks && !value.group_blocks);
        if(CASE==324) assert(value.topology_phase==4 && value.callback_blocks==1 && !value.group_blocks);
        if(CASE==325) assert(value.gc_phase==2 && value.heap_sizes>23 && value.normal_gc_zero && !value.dirty_gc_lock);
        if(CASE==326) assert(value.gc_phase==4 && value.dirty_gc_lock && value.dirty_gc_zero && !value.gc_pool);
    }
    struct knytos_poll_result result;
    assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==(CASE==317 ? EINVAL : EAGAIN));
    static const char message[]="ERTS POST SCHEDULER terminal rejection retains topology lock maps private callbacks GC tables statistics pool and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS POST SCHEDULER unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void inspect_heap(void)
{
    assert(erts_knytos_post_scheduler_ready() && !erts_get_scheduler_data());
    static const Uint first[]={12,38,51,90,142,233,376,610,987};
    uint64_t previous=0,current=0,next=0;
    for(unsigned i=0;;++i) {
        if(erts_knytos_heap_size(i,&current)==ERANGE) break;
        if(i<sizeof(first)/sizeof(first[0])) assert(current==first[i]);
        assert(current>previous && erts_next_heap_size(current,0)==current);
        if(current>previous+1) assert(erts_next_heap_size(previous+1,0)==current);
        if(erts_knytos_heap_size(i+1,&next)==0) {
            assert(erts_next_heap_size(current,1)==next);
            if(next>current+1) {
                assert(erts_next_heap_size(current+1,0)==next);
                uint64_t higher;
                if(erts_knytos_heap_size(i+2,&higher)==0)
                    assert(erts_next_heap_size(current+1,1)==higher);
            }
        }
        previous=current;
    }
    uint64_t untouched=UINT64_MAX;
    assert(erts_knytos_heap_size(UINT_MAX,&untouched)==ERANGE && untouched==UINT64_MAX);
    assert(erts_knytos_heap_size(0,NULL)==EINVAL);
    assert(erts_next_heap_size(0,0)==12 && erts_next_heap_size(0,1)==12);
}
static void *worker(void *payload)
{
    if(CASE==317) {
        experiment.peer=ethr_get_ts_event();capture();ethr_event_set(&experiment.ready);
        erts_knytos_init_post_scheduler();__real_abort();
    }
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    inspect_heap();return payload;
}
int main(void)
{
    if(CASE!=315) assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i) experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    uint64_t untouched=UINT64_MAX;assert(erts_knytos_heap_size(0,&untouched)==EINVAL && untouched==UINT64_MAX);
    if(CASE==318) {capture();erts_knytos_init_post_scheduler();__real_abort();}
    erts_knytos_init_scheduler_layout();
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0);
    if(CASE==319) {capture();erts_init_cpu_topology();__real_abort();}
    if(CASE==320) {capture();erts_init_gc();__real_abort();}
    /* Controlled non-boundary globals qualify the actual normalizer. */
    H_MIN_SIZE=234;BIN_VH_MIN_SIZE=235;
    experiment.armed=1;capture();erts_knytos_init_post_scheduler();experiment.armed=0;
    assert(erts_knytos_post_scheduler_snapshot(&experiment.saved)==0);
    struct erts_knytos_post_snapshot *value=&experiment.saved;
    assert(value->phase==6 && value->topology_phase==5 && value->topology_lock && value->topology_map && value->unbound_scheduler && value->bind_none);
    assert(value->callback_blocks==1 && value->group_blocks==1 && value->reader_map_absent && value->counter_map_published && value->counter_map_empty && value->counter_callback && value->callback_attempts==1);
    assert(value->gc_phase==5 && value->heap_sizes>23 && value->first_heap==12 && value->last_heap>UINT32_MAX && value->normal_gc_zero && value->dirty_gc_lock && value->dirty_gc_zero && value->gc_pool && value->gc_pool_bytes);
    assert(value->heap_min==376 && value->binary_vheap_min==376);
    if(CASE==316) {capture();erts_knytos_init_post_scheduler();__real_abort();}
    if(CASE==327) {capture();(void)erts_next_heap_size(12,2);__real_abort();}
    if(CASE==328) {capture();(void)erts_next_heap_size(value->last_heap,1);__real_abort();}
    if(CASE==329) {capture();erts_thr_progress_register_managed_thread(NULL,NULL,0,0);__real_abort();}
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    if(CASE!=317) ethr_event_set(&experiment.go);
    void *returned;assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    inspect_heap();
    struct erts_knytos_post_snapshot after;assert(erts_knytos_post_scheduler_snapshot(&after)==0 && !memcmp(&after,&experiment.saved,sizeof(after)));
    struct erts_knytos_progress_snapshot progress;assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
    struct erts_knytos_scheduler_snapshot layout;assert(erts_knytos_scheduler_snapshot(&layout)==0 && !memcmp(&layout,&experiment.layout,sizeof(layout)));
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(experiment.set)==0);
    static const char message[]="ERTS POST SCHEDULER actual unbound topology GC tables statistics request pool heap normalization boundaries and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.post",17,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
