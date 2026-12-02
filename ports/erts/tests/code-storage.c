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
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 406
#endif
static struct {
    int argc,armed;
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
    ErtsCodeMFA mfa;byte noncode[8];
} experiment;
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    assert(erts_knytos_code_storage_snapshot(&experiment.storage)==0);
}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject_allocation(ErtsAlcType_t type)
{
    if(experiment.armed && ((CASE==410 && type==ERTS_ALC_T_CATCHES)
                           || (CASE==411 && type==ERTS_ALC_T_CRASH_DUMP))) {
        capture();errno=ENOMEM;return 1;
    }
    return 0;
}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint size)
{
    if(reject_allocation(type))return NULL;
    return __real_erts_sys_alloc(type,extra,size);
}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint size)
{
    if(reject_allocation(type))return NULL;
    return __real_erts_alcu_alloc_ts(type,extra,size);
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
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==406)__real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    struct erts_knytos_code_storage_snapshot s;
    if(CASE==408) {
        assert(!knytos_thread_is_startup() && erts_knytos_code_storage_snapshot(&s)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    } else {
        assert(erts_knytos_code_storage_snapshot(&s)==0 && !memcmp(&s,&experiment.storage,sizeof(s)));unchanged();
        if(CASE==410)assert(s.phase==1 && s.catches_phase==1 && !s.initialized_pools && !s.ranges_phase);
        if(CASE==411)assert(s.phase==2 && s.catches_phase==2 && s.initialized_pools==3
                           && s.shared_vectors==3 && s.catch_slots==1024 && s.ranges_phase==1
                           && s.initialized_ranges==3 && s.empty_ranges==3 && s.literal_capacity==8 && !s.literal_vector);
    }
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==(CASE==408 ? EINVAL : EAGAIN));
    static const char message[]="ERTS CODE STORAGE terminal rejection retains catch vector empty range sets literal scratch worker borrow and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS CODE STORAGE unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void verify_empty(void)
{
    assert(erts_knytos_code_storage_ready() && erts_ranges_sz()==0);
    FunctionInfo fi;memset(&fi,0xa5,sizeof(fi));
    erts_lookup_function_info(&fi,(ErtsCodePtr)experiment.noncode,1);
    assert(!fi.mfa && fi.needed==5 && fi.loc==LINE_INVALID_LOCATION);
    assert(!erts_find_function_from_pc((ErtsCodePtr)experiment.noncode));
    erts_set_current_function(&fi,&experiment.mfa);
    assert(fi.mfa==&experiment.mfa && fi.needed==5 && fi.loc==LINE_INVALID_LOCATION);
}
static void *worker(void *payload)
{
    if(CASE==408)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    if(CASE==408){init_load();__real_abort();}
    verify_empty();return payload;
}
int main(void)
{
    if(CASE!=406)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();if(CASE!=409)erts_knytos_init_bif_core();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0);
    capture();
    if(CASE==409){init_load();__real_abort();}
    if(CASE==410 || CASE==411){experiment.armed=1;init_load();__real_abort();}
    if(CASE==412){beam_catches_init();__real_abort();}
    if(CASE==413){erts_init_ranges();__real_abort();}
    if(CASE!=408)init_load();
    assert(erts_knytos_code_storage_snapshot(&experiment.storage)==0);
    if(CASE!=408) {
        struct erts_knytos_code_storage_snapshot *s=&experiment.storage;
        assert(s->phase==3 && s->catches_phase==2 && s->initialized_pools==3 && s->shared_vectors==3 && s->catch_slots==1024
               && s->ranges_phase==2 && s->initialized_ranges==3 && s->empty_ranges==3 && s->literal_capacity==8 && s->literal_vector
               && !s->range_bytes && !s->total_code_bytes);
    }
    capture();
    if(CASE==407){init_load();__real_abort();}
    if(CASE==414){beam_catches_start_staging();__real_abort();}
    if(CASE==415){beam_catches_end_staging(1);__real_abort();}
    if(CASE==416){(void)beam_catches_cons((ErtsCodePtr)experiment.noncode,BEAM_CATCHES_NIL,NULL);__real_abort();}
    if(CASE==417){beam_catches_delmod(BEAM_CATCHES_NIL,NULL,0,erts_active_code_ix());__real_abort();}
    if(CASE==418){erts_start_staging_ranges(1);__real_abort();}
    if(CASE==419){erts_end_staging_ranges(1);__real_abort();}
    if(CASE==420){erts_update_ranges(NULL,0);__real_abort();}
    if(CASE==421){erts_remove_from_ranges(NULL);__real_abort();}
    if(CASE==422){(void)beam_catches_car(0);__real_abort();}
    if(CASE==423){(void)beam_catches_car_staging(0);__real_abort();}
    experiment.mfa.module=am_erlang;experiment.mfa.function=am_length;experiment.mfa.arity=1;
    if(CASE==406)verify_empty();
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    capture();ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    unchanged();struct erts_knytos_code_storage_snapshot s;
    assert(erts_knytos_code_storage_snapshot(&s)==0 && !memcmp(&s,&experiment.storage,sizeof(s)));
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0
           && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    static const char message[]="ERTS CODE STORAGE actual catch pools empty code ranges literal scratch startup worker lookups and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.code.storage",17,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
