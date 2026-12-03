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
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 503
#endif
static struct {
    int argc,armed,joined;unsigned export_allocations;
    struct erts_knytos_process_snapshot process_index;
    struct erts_knytos_trace_snapshot trace;
    struct erts_knytos_code_lifecycle_snapshot lifecycle;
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
static void save_metadata(void)
{
    assert(erts_knytos_code_lifecycle_snapshot(&experiment.lifecycle)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0 && erts_knytos_trace_metadata_snapshot(&experiment.trace)==0 && erts_knytos_process_core_snapshot(&experiment.process_index)==0);
}
static void capture(void)
{assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);if(knytos_thread_is_startup())save_metadata();}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
int __real_ethr_mutex_init(ethr_mutex*);
int __wrap_ethr_mutex_init(ethr_mutex*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject(ErtsAlcType_t type)
{
    if(experiment.armed) {
        if(type==ERTS_ALC_T_EXPORT)++experiment.export_allocations;
        if((CASE==509 && type==ERTS_ALC_T_RLA_BLOCK_CNTRS)
            || (CASE==510 && type==ERTS_ALC_T_EXPORT && experiment.export_allocations==1)
            || (CASE==512 && type==ERTS_ALC_T_EXPORT && experiment.export_allocations==2)) {
            capture();errno=ENOMEM;return 1;
        }
    }
    return 0;
}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint size)
{if(reject(type))return NULL;return __real_erts_sys_alloc(type,extra,size);}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint size)
{if(reject(type))return NULL;return __real_erts_alcu_alloc_ts(type,extra,size);}
int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    if(experiment.armed) {
        struct erts_knytos_code_lifecycle_snapshot v;assert(erts_knytos_code_lifecycle_snapshot(&v)==0);
        if((CASE==508 && v.literal_phase==1) || (CASE==511 && v.purge_phase==1)) {capture();return ENOMEM;}
    }
    return __real_ethr_mutex_init(mutex);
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





static void inspect(void)
{
    assert(erts_knytos_code_lifecycle_ready() && !erts_get_scheduler_data() && !BeamOpsAreInitialized());
    assert(erts_get_outstanding_system_requests_limit()==64 && !erts_ptab_count(&erts_proc));
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==503)__real_abort();
    struct knytos_allocation_stats stats;assert(knytos_allocation_stats(&stats)==KNYTOS_OK);
    assert(stats.blocks==experiment.retained.blocks && stats.requested_bytes==experiment.retained.requested_bytes);
    if(CASE==505 || CASE==514 || CASE==517) {
        assert(!knytos_thread_is_startup() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
        struct erts_knytos_code_lifecycle_snapshot v;memset(&v,0xa5,sizeof(v));
        unsigned char before[sizeof(v)];memcpy(before,&v,sizeof(v));
        assert(erts_knytos_code_lifecycle_phase()==UINT_MAX && erts_knytos_code_lifecycle_snapshot(&v)==EINVAL && !memcmp(before,&v,sizeof(v)));
        inspect();
    } else {
        unchanged();struct erts_knytos_code_lifecycle_snapshot v;
        assert(erts_knytos_code_lifecycle_snapshot(&v)==0 && !memcmp(&v,&experiment.lifecycle,sizeof(v)));
        unsigned phase=(CASE==504 || CASE==515) ? 3 : CASE==511 || CASE==512 ? 2 : CASE>=508 && CASE<=510 ? 1 : 0;
        assert(v.phase==phase && v.no_collector && v.no_purger);
        if(CASE==508)assert(v.literal_phase==1 && !v.literal_lock && !v.counter_array && !v.purge_phase);
        if(CASE==509)assert(v.literal_phase==2 && v.literal_lock && !v.counter_array && !v.counters_initialized);
        if(CASE==510)assert(v.literal_phase==3 && v.counter_array && v.counter_defaults==1 && !v.wait_export && !v.purge_phase);
        if(CASE==511)assert(v.literal_phase==4 && v.wait_export && v.purge_phase==1 && !v.purge_lock);
        if(CASE==512)assert(v.literal_phase==4 && v.wait_export && v.purge_phase==2 && v.purge_lock && !v.purge_export);
        if(v.literal_phase>=2)assert(v.empty_release_queue && v.no_copy_area && v.no_block_area && !v.block_index && !v.wait_scheduler && !v.block_state);
    }
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==505 || CASE==514 || CASE==517) ? EINVAL : EAGAIN));
    static const char message[]="ERTS CODE LIFECYCLE terminal rejection retains literal and purge locks counter array export prefixes original backing and worker borrow PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS CODE LIFECYCLE unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void *worker(void *payload)
{
    if(CASE==505 || CASE==514 || CASE==517)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    inspect();
    if(CASE==505){capture();erts_knytos_init_code_lifecycle(64);__real_abort();}
    if(CASE==517){capture();(void)erts_export_put(am_erlang,am_put,2);__real_abort();}
    assert(erts_set_outstanding_system_requests_limit(256)==64 && erts_get_outstanding_system_requests_limit()==256);
    assert(erts_set_outstanding_system_requests_limit(64)==256);inspect();
    if(CASE==514){capture();erts_thr_fatal_error(ENOTSUP,"retain code lifecycle worker");}
    return payload;
}
int main(void)
{
    if(CASE!=503)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();
    if(CASE!=506)erts_knytos_init_trace_metadata();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    save_metadata();unsigned original_exports=experiment.bifs.private_exports;
    if(CASE==506){capture();erts_knytos_init_code_lifecycle(64);__real_abort();}
    if(CASE==507){capture();erts_knytos_init_code_lifecycle(0);__real_abort();}
    if(CASE==513){capture();(void)erts_get_outstanding_system_requests_limit();__real_abort();}
    if(CASE==516){capture();(void)erts_set_outstanding_system_requests_limit(128);__real_abort();}
    experiment.armed=1;erts_knytos_init_code_lifecycle(64);experiment.armed=0;
    assert(experiment.export_allocations==2);inspect();
    assert(erts_set_outstanding_system_requests_limit(128)==64 && erts_get_outstanding_system_requests_limit()==128);
    assert(!erts_set_outstanding_system_requests_limit(0) && !erts_set_outstanding_system_requests_limit((Uint)ERTS_MAX_PROCESSES+1) && erts_get_outstanding_system_requests_limit()==128);
    assert(erts_set_outstanding_system_requests_limit(64)==128);save_metadata();
    struct erts_knytos_code_lifecycle_snapshot *v=&experiment.lifecycle;
    assert(v->phase==3 && v->constructor_phase==3 && v->literal_phase==4 && v->purge_phase==3);
    assert(v->literal_lock && v->purge_lock && v->counter_array && v->counters_initialized==1 && v->counter_defaults==1 && v->counter_bytes>0);
    assert(v->empty_release_queue && v->no_copy_area && v->no_block_area && v->no_collector && v->no_purger && !v->block_index && !v->wait_scheduler && !v->block_state);
    assert(v->wait_export && v->purge_export && v->empty_purge && v->default_vectors && v->process_capacity==10 && v->fun_capacity==10 && v->request_limit==64);
    assert(experiment.bifs.export_creation==4 && experiment.bifs.private_exports==original_exports+2 && experiment.bifs.initialized_exports==experiment.bifs.private_exports && experiment.bifs.lambdas==experiment.bifs.private_exports);
    if(CASE==504){capture();erts_knytos_init_code_lifecycle(64);__real_abort();}
    if(CASE==515){capture();(void)erts_export_put(am_erlang,am_put,2);__real_abort();}
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);experiment.joined=1;
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    inspect();unchanged();struct erts_knytos_code_lifecycle_snapshot after;
    assert(erts_knytos_code_lifecycle_snapshot(&after)==0 && !memcmp(&after,&experiment.lifecycle,sizeof(after)));
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    const char *message="ERTS CODE LIFECYCLE actual locks counters two bounded exports purge defaults request limit worker atomics and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.code.lifecycle",19,message,strlen(message),&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
