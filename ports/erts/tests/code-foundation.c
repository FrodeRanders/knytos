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
#include "erl_debugger.h"
#include "code_ix.h"
#include "erl_fun.h"
#include "erl_cpu_topology.h"
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_scheduler_layout.h"
#include "erts_post_scheduler.h"
#include "erts_code_foundation.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 330
#endif
static struct {
    int argc,armed;
    unsigned allocations,mutex_calls;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_code_snapshot saved;
    struct erts_knytos_progress_snapshot progress;
    struct erts_knytos_scheduler_snapshot layout;
    struct erts_knytos_post_snapshot post;
    ErtsPollSet *set;
    ErtsSysFdType timer;
    ethr_event ready,go;
    ethr_tid tid;
    ethr_ts_event *peer;
    int table_bytes;
} experiment;
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    if(knytos_thread_is_startup()) {
        assert(erts_knytos_code_foundation_snapshot(&experiment.saved)==0);
        assert(erts_knytos_progress_snapshot(&experiment.progress)==0);
    }
}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
int __real_ethr_mutex_init(ethr_mutex*);
int __wrap_ethr_mutex_init(ethr_mutex*);
int __real_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject_allocation(ErtsAlcType_t type)
{
    if(experiment.armed && type==ERTS_ALC_T_EXPORT_TABLE && erts_knytos_code_foundation_phase()==3) {
        ++experiment.allocations;
        if((CASE==340 && experiment.allocations==5) || (CASE==341 && experiment.allocations==6)
            || (CASE==343 && experiment.allocations==2) || (CASE==344 && experiment.allocations==1)) {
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
int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    if(experiment.armed && CASE==338 && erts_knytos_code_foundation_phase()==2
        && ++experiment.mutex_calls==2) {capture();return ENOMEM;}
    return __real_ethr_mutex_init(mutex);
}
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *mutex,ethr_rwmutex_opt *options)
{
    if(experiment.armed && ((CASE==337 && erts_knytos_code_foundation_phase()==1)
        || (CASE==339 && erts_knytos_code_foundation_phase()==3))) {capture();return ENOMEM;}
    return __real_ethr_rwmutex_init_opt(mutex,options);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==330) __real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    if(CASE==332) {
        assert(!knytos_thread_is_startup() && erts_knytos_code_foundation_ready());
        struct erts_knytos_code_snapshot value;
        assert(erts_knytos_code_foundation_phase()==UINT_MAX && erts_knytos_code_foundation_snapshot(&value)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    } else {
        struct erts_knytos_code_snapshot value;
        struct erts_knytos_progress_snapshot progress;
        assert(erts_knytos_code_foundation_snapshot(&value)==0 && !memcmp(&value,&experiment.saved,sizeof(value)));
        assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
        unsigned phase=CASE==331 || CASE==342 ? 4 : CASE<=336 ? 0 : CASE==337 ? 1 : CASE==338 ? 2 : 3;
        assert(value.phase==phase && value.debugger_inactive && value.unloaded_fun_sentinel && value.interpreter_unstarted);
        if(CASE==337) assert(value.debugger_phase==1 && !value.permission_locks);
        if(CASE==338) assert(value.code_index_phase==1 && value.permission_locks==1 && value.empty_permissions==1);
        if(CASE==339) assert(value.fun_phase==1 && !value.fun_lock && !value.fun_hashes && !value.fun_tables);
        if(CASE==340) assert(value.fun_lock && value.fun_hashes==2 && value.fun_tables==2);
        if(CASE==341) assert(value.fun_hashes==3 && value.fun_tables==2);
        if(CASE==343) assert(value.fun_hashes==1 && !value.fun_tables);
        if(CASE==344) assert(value.fun_lock && !value.fun_hashes && !value.fun_tables);
        assert(value.callback_sets==value.fun_hashes && value.empty_hashes==value.fun_hashes && value.empty_fun_tables==value.fun_tables);
    }
    struct knytos_poll_result result;
    assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==(CASE==332 ? EINVAL : EAGAIN));
    static const char message[]="ERTS CODE FOUNDATION terminal rejection retains debugger permissions fun locks hashes directories callbacks and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS CODE FOUNDATION unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void inspect_tables(void)
{
    assert(erts_knytos_code_foundation_ready() && !erts_get_scheduler_data());
    assert(erts_active_code_ix()==0 && erts_staging_code_ix()==0);
    assert(erts_fun_entries_sz()==0 && erts_fun_table_sz()>0);
    assert(erts_fun_table_sz()==experiment.table_bytes && !BeamOpsAreInitialized());
}
static void *worker(void *payload)
{
    if(CASE==332) {
        experiment.peer=ethr_get_ts_event();capture();ethr_event_set(&experiment.ready);
        erts_knytos_init_code_foundation();__real_abort();
    }
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    inspect_tables();return payload;
}
int main(void)
{
    if(CASE!=330) assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i) experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    if(CASE==333) {capture();erts_knytos_init_code_foundation();__real_abort();}
    erts_knytos_init_post_scheduler();
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0);
    if(CASE==334) {capture();erts_init_debugger();__real_abort();}
    if(CASE==335) {capture();erts_code_ix_init();__real_abort();}
    if(CASE==336) {capture();erts_init_fun_table();__real_abort();}
    experiment.armed=1;capture();erts_knytos_init_code_foundation();experiment.armed=0;
    assert(erts_knytos_code_foundation_snapshot(&experiment.saved)==0);
    struct erts_knytos_code_snapshot *value=&experiment.saved;
    assert(value->phase==4 && value->debugger_phase==2 && value->debugger_inactive);
    assert(value->code_index_phase==2 && value->permission_locks==2 && value->empty_permissions==2);
    assert(!value->active_index && !value->staging_index && !value->outstanding_barriers);
    assert(value->fun_phase==2 && value->fun_lock && value->fun_hashes==3 && value->fun_tables==3 && value->empty_fun_tables==3);
    assert(value->callback_sets==3 && value->empty_hashes==3 && value->bucket_slots==1536 && !value->fun_entry_bytes);
    assert(value->unloaded_fun_sentinel && value->interpreter_unstarted);
    if(CASE==331) {capture();erts_knytos_init_code_foundation();__real_abort();}
    if(CASE==342) {capture();erts_thr_progress_register_managed_thread(NULL,NULL,0,0);__real_abort();}
    experiment.table_bytes=erts_fun_table_sz();inspect_tables();
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    if(CASE!=332) ethr_event_set(&experiment.go);
    void *returned;assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    inspect_tables();
    struct erts_knytos_code_snapshot after;assert(erts_knytos_code_foundation_snapshot(&after)==0 && !memcmp(&after,&experiment.saved,sizeof(after)));
    struct erts_knytos_progress_snapshot progress;assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
    struct erts_knytos_scheduler_snapshot layout;assert(erts_knytos_scheduler_snapshot(&layout)==0 && !memcmp(&layout,&experiment.layout,sizeof(layout)));
    struct erts_knytos_post_snapshot post;assert(erts_knytos_post_scheduler_snapshot(&post)==0 && !memcmp(&post,&experiment.post,sizeof(post)));
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(experiment.set)==0);
    static const char message[]="ERTS CODE FOUNDATION actual debugger code permissions empty staged fun tables interpreter sentinel and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.code",17,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
