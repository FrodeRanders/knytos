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
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 451
#endif
static struct {
    int argc,armed,allocations;
    Hash *private_hash; /* Borrowed allocation witness; never cleanup authority. */
    struct erts_knytos_trace_snapshot trace;
    Eterm weak_words[3];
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

static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    assert(erts_knytos_trace_metadata_snapshot(&experiment.trace)==0);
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
    if(experiment.armed && type==ERTS_ALC_T_TRACER_NIF) {
        ++experiment.allocations;
        if((CASE==459 && experiment.allocations==1) || (CASE==460 && experiment.allocations==2)) {
            capture();errno=ENOMEM;return 1;
        }
    }
    return 0;
}
static void witness(ErtsAlcType_t type,void *pointer)
{
    if(experiment.armed && type==ERTS_ALC_T_TRACER_NIF && experiment.allocations==1)
        experiment.private_hash=pointer;
}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint size)
{
    if(reject_allocation(type))return NULL;
    void *p=__real_erts_sys_alloc(type,extra,size);witness(type,p);return p;
}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint size)
{
    if(reject_allocation(type))return NULL;
    void *p=__real_erts_alcu_alloc_ts(type,extra,size);witness(type,p);return p;
}
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *mutex,ethr_rwmutex_opt *options)
{
    unsigned phase=erts_knytos_trace_metadata_phase();
    if(experiment.armed && ((CASE==455 && phase==1) || (CASE==456 && phase==2)
                            || (CASE==458 && phase==3))) {capture();return ENOMEM;}
    return __real_ethr_rwmutex_init_opt(mutex,options);
}
int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    unsigned phase=erts_knytos_trace_metadata_phase();
    if(experiment.armed && ((CASE==457 && phase==2) || (CASE==461 && phase==4))) {capture();return ENOMEM;}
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
}

_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==451)__real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    struct erts_knytos_trace_snapshot s;
    if(CASE==453 || CASE==468) {
        assert(!knytos_thread_is_startup() && erts_knytos_trace_metadata_snapshot(&s)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    } else {
        assert(erts_knytos_trace_metadata_snapshot(&s)==0 && !memcmp(&s,&experiment.trace,sizeof(s)));unchanged();
        if(CASE>=455 && CASE<=461) {
            assert(s.phase==(CASE==455 ? 1 : CASE<=457 ? 2 : CASE<=460 ? 3 : 4));
            assert(s.session_phase==(CASE==455 ? 0 : CASE==456 ? 2 : CASE==457 ? 3 : 4));
            assert(s.tracer_phase==(CASE<=457 ? 0 : CASE==458 ? 1 : CASE<=460 ? 2 : 3));
            assert(s.bp_phase==(CASE==461 ? 1 : 0));
            if(CASE==460) {
                assert(experiment.private_hash && !experiment.private_hash->is_allocated
                       && !experiment.private_hash->nobjs && experiment.private_hash->fun.hash
                       && !strcmp(experiment.private_hash->name,"tracer_hash"));
                /* bucket is not yet initialized; do not read it. */
            }
        }
        assert(s.dispatcher_unstarted && s.trap_unstarted);
    }
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==453 || CASE==468) ? EINVAL : EAGAIN));
    static const char message[]="ERTS TRACE METADATA terminal rejection retains session locks tracer hash breakpoint state worker borrow and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS TRACE METADATA unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void inspect(void)
{
    assert(erts_knytos_trace_metadata_ready());
    assert(erts_get_system_profile()==NIL && erts_get_system_monitor(&erts_trace_session_0)==NIL);
    assert(erts_knytos_trace_has_module(am_erlang)==0 && erts_knytos_trace_has_module(am_logger)==0
           && erts_knytos_trace_has_module(NIL)==-EINVAL);
    assert(arityval(experiment.weak_words[0])==2 && experiment.weak_words[1]==am_legacy
           && experiment.weak_words[2]==am_default);
    assert(!erts_atomic32_read_nob(&erts_active_bp_index));
}
static void *worker(void *payload)
{
    if(CASE==453 || CASE==468)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    if(CASE==453){erts_knytos_init_trace_metadata();__real_abort();}
    if(CASE==468){erts_init_trace();__real_abort();}
    inspect();assert(erts_get_system_logger()==am_undefined);return payload;
}
int main(void)
{
    if(CASE!=451)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();
    if(CASE!=454)init_load();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0);
    capture();
    if(CASE==454){erts_knytos_init_trace_metadata();__real_abort();}
    if(CASE==462){erts_knytos_init_trace_session_metadata();__real_abort();}
    if(CASE==463){erts_bp_init();__real_abort();}
    if(CASE==464){erts_init_trace();__real_abort();}
    if(CASE==465){erts_bif_trace_init();__real_abort();}
    if(CASE==469){(void)erts_get_system_logger();__real_abort();}
    if(CASE!=453) {
        experiment.armed=1;erts_knytos_init_trace_metadata();experiment.armed=0;
        assert(erts_knytos_trace_metadata_snapshot(&experiment.trace)==0);
        struct erts_knytos_trace_snapshot *s=&experiment.trace;
        assert(s->phase==5 && s->session_phase==4 && s->bp_phase==2 && s->tracer_phase==3
               && s->session_defaults && s->empty_sessions && s->empty_cleaner && s->counters_zero
               && s->system_defaults && s->hash_present && s->hash_buckets==16 && !s->hash_objects
               && s->hash_callbacks==7 && s->dispatcher_unstarted && s->trap_unstarted && !s->breakpoint_index);
    }
    capture();
    if(CASE==452){erts_knytos_init_trace_metadata();__real_abort();}
    if(CASE==466){erts_queue_error_logger_message(NIL,NIL,NULL);__real_abort();}
    if(CASE==467){(void)erts_tracer_nif_clear();__real_abort();}
    if(CASE==451) {
        Eterm *hp=experiment.weak_words;
        Eterm term=erts_make_trace_session_weak_ref(&erts_trace_session_0,&hp);
        assert(hp==experiment.weak_words+3 && tuple_val(term)==experiment.weak_words);
        inspect();assert(erts_get_system_logger()==am_logger);
        assert(erts_set_system_logger(NIL)==THE_NON_VALUE);
        assert(erts_set_system_logger(am_undefined)==am_logger);
    }
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    capture();ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    unchanged();struct erts_knytos_trace_snapshot s;
    assert(erts_knytos_trace_metadata_snapshot(&s)==0 && !memcmp(&s,&experiment.trace,sizeof(s)));
    assert(erts_set_system_logger(am_logger)==am_undefined);
    assert(erts_knytos_trace_metadata_snapshot(&s)==0 && s.system_defaults);
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0
           && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    static const char message[]="ERTS TRACE METADATA actual legacy session locks empty tracer hash logger profile weak tuple breakpoint state worker reads and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.trace.metadata",19,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
