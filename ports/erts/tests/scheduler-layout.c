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
#include "erl_process.h"
#include "erl_ptab.h"
#include "erl_osenv.h"
#include "erl_thr_queue.h"
#include "erl_thr_progress.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_scheduler_layout.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 300
#endif
static struct {
    int argc,armed;
    unsigned mutex_calls,sleep_calls,register_calls,port_pool_calls;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_scheduler_snapshot saved;
    struct erts_knytos_progress_snapshot progress;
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
        assert(erts_knytos_scheduler_snapshot(&experiment.saved)==0);
        assert(erts_knytos_progress_snapshot(&experiment.progress)==0);
    }
}
void *__real_erts_alloc_permanent_aligned(ErtsAlcType_t,Uint,Uint);
void *__wrap_erts_alloc_permanent_aligned(ErtsAlcType_t,Uint,Uint);
int __real_ethr_mutex_init(ethr_mutex*);
int __wrap_ethr_mutex_init(ethr_mutex*);
int __real_ethr_tsd_key_create(ethr_tsd_key*,char*);
int __wrap_ethr_tsd_key_create(ethr_tsd_key*,char*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
void *__wrap_erts_alloc_permanent_aligned(ErtsAlcType_t type,Uint size,Uint alignment)
{
    if(experiment.armed) {
        unsigned phase=erts_knytos_scheduler_layout_phase();
        if(type==ERTS_ALC_T_SCHDLR_SLP_INFO) ++experiment.sleep_calls;
        if(type==ERTS_ALC_T_BEAM_REGISTER) ++experiment.register_calls;
        if(type==ERTS_ALC_T_PRE_ALLOC_DATA && phase==7) ++experiment.port_pool_calls;
        if((CASE==305 && type==ERTS_ALC_T_PRE_ALLOC_DATA && phase==1)
           || (CASE==307 && type==ERTS_ALC_T_SCHDLR_SLP_INFO && experiment.sleep_calls==3)
           || (CASE==308 && type==ERTS_ALC_T_BEAM_REGISTER && experiment.register_calls==2)
           || (CASE==309 && type==ERTS_ALC_T_MISC_AUX_WORK_Q)
           || (CASE==310 && type==ERTS_ALC_T_LL_MPATHS)
           || (CASE==313 && phase==7 && type==ERTS_ALC_T_PRE_ALLOC_DATA && experiment.port_pool_calls==2)) {
            capture();erts_alloc_enomem(type,size);
        }
    }
    return __real_erts_alloc_permanent_aligned(type,size,alignment);
}
int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    if(experiment.armed) {
        unsigned phase=erts_knytos_scheduler_layout_phase();
        if((CASE==306 && phase==2) || (CASE==311 && phase==6)) {
            ++experiment.mutex_calls;
            if(experiment.mutex_calls==(CASE==306 ? 5u : 2u)) {capture();return ENOMEM;}
        }
    }
    return __real_ethr_mutex_init(mutex);
}
int __wrap_ethr_tsd_key_create(ethr_tsd_key *key,char *name)
{
    if(experiment.armed && CASE==312 && erts_knytos_scheduler_layout_phase()==7) {capture();return EAGAIN;}
    return __real_ethr_tsd_key_create(key,name);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==300) __real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    if(CASE==302) {
        assert(!knytos_thread_is_startup() && erts_knytos_scheduler_layout_ready());
        struct erts_knytos_scheduler_snapshot unused;
        assert(erts_knytos_scheduler_layout_phase()==UINT_MAX && erts_knytos_scheduler_snapshot(&unused)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    } else {
        struct erts_knytos_scheduler_snapshot value;
        struct erts_knytos_progress_snapshot progress;
        assert(erts_knytos_scheduler_snapshot(&value)==0 && !memcmp(&value,&experiment.saved,sizeof(value)));
        assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
        unsigned expected=(CASE==301 || CASE==314) ? 8 : CASE==303 || CASE==304 ? 0 : CASE==305 ? 1 : CASE==306 ? 2 : CASE==307 ? 3 : CASE==308 ? 4 : CASE==309 ? 5 : CASE<=311 ? 6 : 7;
        assert(value.phase==expected);
        if(CASE==306) assert(value.runq_locks==3 && value.dirty_sleep_locks==1 && value.runq_initialized==2);
        if(CASE==307) assert(value.sleep_blocks==2 && value.sleep_initialized==3);
        if(CASE==308) assert(value.registers==1 && value.normal_records==1 && !value.dirty_records && value.data_blocks==4);
        if(CASE==309) assert(value.local_pools==3 && !value.aux_queue_owner && !value.aux_queues);
        if(CASE==310) assert(value.balance_lock && !value.migration_owner && !value.suspend_lock);
        if(CASE==311) assert(value.migration_published && value.migration_free==7 && !value.suspend_lock);
        if(CASE==312) assert(value.port_phase==1 && !value.port_pools);
        if(CASE==313) assert(value.port_phase==2 && value.port_pools==1 && value.port_threads==3);
    }
    struct knytos_poll_result result;
    assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==(CASE==302 ? EINVAL : EAGAIN));
    static const char message[]="ERTS SCHEDULER LAYOUT terminal rejection retains accepted pools run queues records callback bindings keys and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS SCHEDULER LAYOUT unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void inspect_record(ErtsSchedulerData *esdp,ErtsSchedType type)
{
    assert(esdp->type==type && esdp->registers && !((uintptr_t)esdp->registers%ERTS_CACHE_LINE_SIZE));
    assert(!esdp->timer_wheel && !esdp->current_process && !esdp->current_port && !esdp->current_nif && !esdp->match_pseudo_process);
    assert(esdp->ssi && esdp->ssi->esdp==esdp && !esdp->ssi->event);
    assert(!erts_atomic32_read_nob(&esdp->ssi->flags) && !erts_atomic32_read_nob(&esdp->ssi->aux_work));
    assert(esdp->atom_cache_map.sz==0 && esdp->atom_cache_map.hdr_sz==-1 && !esdp->atom_cache_map.long_atoms);
    for(unsigned i=0;i<ERTS_ATOM_CACHE_SIZE;++i) assert(esdp->atom_cache_map.cache[i].iix==-1);
    assert(esdp->run_queue->scheduler==esdp && !esdp->run_queue->procs.context_switches);
    if(type==ERTS_SCHED_NORMAL) assert(esdp->no==1 && !esdp->dirty_no && !esdp->dirty_shadow_process);
    else {
        Process *p=esdp->dirty_shadow_process;
        assert(!esdp->no && esdp->dirty_no==1 && p && p->common.id==ERTS_INVALID_PID);
        assert(p->static_flags==ERTS_STC_FLG_SHADOW_PROC && !p->heap && !p->sig_qs.first);
        assert(erts_atomic32_read_nob(&p->state)==(ERTS_PSFLG_ACTIVE|ERTS_PSFLG_DIRTY_RUNNING|ERTS_PSFLG_PROXY));
    }
}
static void inspect_layout(void)
{
    assert(erts_knytos_scheduler_layout_ready() && !erts_get_scheduler_data());
    assert(erts_no_schedulers==1 && erts_no_dirty_cpu_schedulers==1 && erts_no_dirty_io_schedulers==1 && erts_no_total_schedulers==3);
    assert(erts_no_run_queues==1 && erts_no_aux_work_threads==2 && !erts_no_dirty_alloc_instances);
    assert(!erts_ptab_count(&erts_proc));
    for(unsigned i=0;i<3;++i) {
        ErtsRunQueue *q=ERTS_RUNQ_IX(i);erts_mtx_lock(&q->mtx);
        assert(q->ix==(int)i && !erts_atomic32_read_nob(&q->len) && !q->waiting && !q->sleepers.list);
        assert(!q->misc.start && !q->ports.start && !q->ports.end);
        for(unsigned j=0;j<ERTS_NO_PROC_PRIO_LEVELS;++j) assert(!erts_atomic32_read_nob(&q->procs.prio_info[j].len));
        erts_mtx_unlock(&q->mtx);
    }
    inspect_record(ERTS_SCHEDULER_IX(0),ERTS_SCHED_NORMAL);
    inspect_record(ERTS_DIRTY_CPU_SCHEDULER_IX(0),ERTS_SCHED_DIRTY_CPU);
    inspect_record(ERTS_DIRTY_IO_SCHEDULER_IX(0),ERTS_SCHED_DIRTY_IO);
}
static void *worker(void *payload)
{
    if(CASE==302) {
        experiment.peer=ethr_get_ts_event();capture();ethr_event_set(&experiment.ready);
        erts_knytos_init_scheduler_layout();__real_abort();
    }
    assert(erts_knytos_scheduler_layout_ready());
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    inspect_layout();return payload;
}
int main(void)
{
    if(CASE!=300) assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i) experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    if(CASE==303) {capture();erts_knytos_init_scheduler_layout();__real_abort();}
    erts_knytos_init_process_core(-1,1024,0);
    if(CASE==304) {capture();erts_init_scheduling(1,0,1,1,1,1);__real_abort();}
    experiment.armed=1;capture();erts_knytos_init_scheduler_layout();experiment.armed=0;
    assert(erts_knytos_scheduler_snapshot(&experiment.saved)==0);
    assert(experiment.saved.phase==8 && experiment.saved.local_pools==5 && experiment.saved.port_pools==2 && experiment.saved.port_phase==3 && experiment.saved.port_threads==3);
    assert(experiment.saved.runq_owner && experiment.saved.runq_locks==3 && experiment.saved.dirty_sleep_locks==2 && experiment.saved.runq_initialized==3);
    assert(experiment.saved.sleep_blocks==3 && experiment.saved.sleep_initialized==4 && experiment.saved.registers==3);
    assert(experiment.saved.data_blocks==5 && experiment.saved.normal_records==1 && experiment.saved.dirty_records==2 && experiment.saved.shadow_blocks==1);
    assert(experiment.saved.aux_queue_owner && experiment.saved.aux_queues==2 && experiment.saved.empty_aux_queues==2 && experiment.saved.callback_matches==2);
    assert(experiment.saved.balance_lock && experiment.saved.migration_owner && experiment.saved.migration_published && experiment.saved.migration_free==7 && experiment.saved.suspend_lock);
    assert(experiment.saved.halt_progress==-1 && experiment.saved.halt_code==INT_MIN && experiment.saved.pool_bytes);
    if(CASE==301) {capture();erts_knytos_init_scheduler_layout();__real_abort();}
    if(CASE==314) {capture();erts_thr_progress_register_managed_thread(NULL,NULL,0,0);__real_abort();}
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    if(CASE!=302) ethr_event_set(&experiment.go);
    void *returned;assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    inspect_layout();
    struct erts_knytos_scheduler_snapshot after;assert(erts_knytos_scheduler_snapshot(&after)==0 && !memcmp(&after,&experiment.saved,sizeof(after)));
    struct erts_knytos_progress_snapshot progress;assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
    assert(!progress.managed_registered && !progress.unmanaged_registered);
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(experiment.set)==0);
    static const char message[]="ERTS SCHEDULER LAYOUT actual run queues sleep records registers shadow processes auxiliary queues pools and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.schedulers",23,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
