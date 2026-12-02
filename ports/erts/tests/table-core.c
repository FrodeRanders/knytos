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
#include "export.h"
#include "erl_record.h"
#include "module.h"
#include "erl_message.h"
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
#include "atom.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 360
#endif
extern const Export *erts_find_export_entry(Eterm,Eterm,unsigned,ErtsCodeIndex);
extern const ErtsRecordEntry *erts_record_find_entry(Eterm,Eterm,ErtsCodeIndex);
static struct {
    int argc,armed;
    unsigned allocations,locks;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_table_snapshot saved;
    struct erts_knytos_atom_snapshot atoms;
    struct erts_knytos_progress_snapshot progress;
    struct erts_knytos_code_snapshot code;
    struct erts_knytos_post_snapshot post;
    struct erts_knytos_scheduler_snapshot layout;
    ErtsPollSet *set;ErtsSysFdType timer;
    ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
    /* Own the unpublished message reference through the exact worker join. */
    void *message;
} experiment;
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    if(knytos_thread_is_startup()) {
        assert(erts_knytos_table_core_snapshot(&experiment.saved)==0);
        assert(erts_knytos_progress_snapshot(&experiment.progress)==0);
    }
}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
int __real_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject_allocation(ErtsAlcType_t type)
{
    unsigned phase=erts_knytos_table_core_phase();
    unsigned selected=CASE<=366 ? 1 : CASE<=369 ? 2 : CASE<=372 ? 3 : CASE<=374 ? 4 : 5;
    if(experiment.armed && phase==selected && ((phase==1 && type==ERTS_ALC_T_EXPORT_TABLE)
        || (phase==2 && type==ERTS_ALC_T_RECORD_TABLE) || (phase==3 && type==ERTS_ALC_T_MODULE_TABLE)
        || (phase==4 && type==ERTS_ALC_T_REG_TABLE) || (phase==5 && type==ERTS_ALC_T_PRE_ALLOC_DATA))) {
        unsigned n=++experiment.allocations;
        if((CASE==365 && n==1) || (CASE==366 && n==6) || (CASE==368 && n==3)
           || (CASE==369 && n==4) || (CASE==370 && n==5) || (CASE==371 && n==6)
           || CASE==374 || CASE==375) {capture();errno=ENOMEM;return 1;}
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
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *mutex,ethr_rwmutex_opt *options)
{
    unsigned phase=erts_knytos_table_core_phase();
    if(experiment.armed && ((CASE==364 && phase==1) || (CASE==367 && phase==2)
        || (CASE==372 && phase==3 && ++experiment.locks==2) || (CASE==373 && phase==4))) {capture();return ENOMEM;}
    return __real_ethr_rwmutex_init_opt(mutex,options);
}
static void check_prefix(const struct erts_knytos_index_prefix *v,unsigned started,unsigned hashes,unsigned directories)
{
    assert(v->started==started && v->hashes==hashes && v->directories==directories);
    assert(v->empty_hashes==hashes && v->callbacks==hashes && v->empty_tables==directories);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==360)__real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    if(CASE==362) {
        struct erts_knytos_table_snapshot value;
        assert(!knytos_thread_is_startup() && erts_knytos_table_core_ready());
        assert(erts_knytos_table_core_phase()==UINT_MAX && erts_knytos_table_core_snapshot(&value)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    } else {
        struct erts_knytos_table_snapshot value;struct erts_knytos_progress_snapshot progress;
        assert(erts_knytos_table_core_snapshot(&value)==0 && !memcmp(&value,&experiment.saved,sizeof(value)));
        assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
        unsigned phase=CASE==361 || CASE==376 ? 6 : CASE==363 || CASE==377 ? 0 : CASE<=366 ? 1 : CASE<=369 ? 2 : CASE<=372 ? 3 : CASE<=374 ? 4 : 5;
        assert(value.phase==phase);
        if(CASE==364)assert(value.export_phase==1 && !value.export_lock);
        if(CASE==365) {assert(value.export_lock);check_prefix(&value.exports,1,0,0);}
        if(CASE==366)check_prefix(&value.exports,3,3,2);
        if(CASE==367) {check_prefix(&value.exports,3,3,3);assert(!value.record_lock);}
        if(CASE==368)check_prefix(&value.records,2,1,1);
        if(CASE==369)check_prefix(&value.records,2,2,1);
        if(CASE==370)check_prefix(&value.modules,3,2,2);
        if(CASE==371)check_prefix(&value.modules,3,3,2);
        if(CASE==372) {check_prefix(&value.modules,3,3,3);assert(value.module_locks==1 && value.module_phase==1);}
        if(CASE==373)assert(value.module_locks==3 && value.register_phase==1 && !value.register_lock);
        if(CASE==374)assert(value.register_phase==2 && value.register_lock && !value.register_hash);
        if(CASE==375)assert(value.register_hash && value.register_empty && value.message_phase==1 && !value.message_chunks);
    }
    struct knytos_poll_result result;
    assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==(CASE==362 ? EINVAL : EAGAIN));
    static const char message[]="ERTS TABLE CORE terminal rejection retains staged locks hashes directories module locks registration pool and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS TABLE CORE unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void read_empty_tables(void)
{
    assert(erts_knytos_table_core_ready() && !erts_get_scheduler_data());
    for(ErtsCodeIndex i=0;i<ERTS_NUM_CODE_IX;++i) {
        assert(!erts_find_export_entry(am_erlang,am_apply,2,i));
        assert(!erts_record_find_entry(am_erlang,am_true,i));
        erts_rwmtx_rlock(&the_old_code_rwlocks[i]);
        assert(!erts_get_module(am_erlang,i) && module_code_size(i)==0);
        erts_rwmtx_runlock(&the_old_code_rwlocks[i]);
    }
    assert(!export_entries_sz() && !module_table_sz());
}
static void *worker(void *payload)
{
    if(CASE==362) {
        experiment.peer=ethr_get_ts_event();capture();ethr_event_set(&experiment.ready);
        erts_knytos_init_table_core();__real_abort();
    }
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    read_empty_tables();
    experiment.message=erts_alloc_message_ref();assert(experiment.message);
    memset(experiment.message,0,sizeof(ErtsMessageRef));
    return payload;
}
int main(void)
{
    if(CASE!=360)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    if(CASE==363) {capture();erts_knytos_init_table_core();__real_abort();}
    init_atom_table();assert(erts_knytos_atom_core_snapshot(&experiment.atoms)==0);
    if(CASE==377) {capture();init_module_table();__real_abort();}
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0);
    /* Fault ordinals belong to one selected constructor, not the whole graph. */
    experiment.armed=CASE>=364 && CASE<=375;capture();erts_knytos_init_table_core();experiment.armed=0;
    assert(erts_knytos_table_core_snapshot(&experiment.saved)==0);
    struct erts_knytos_table_snapshot *value=&experiment.saved;
    assert(value->phase==6 && value->export_phase==2 && value->record_phase==2 && value->module_phase==2);
    assert(value->export_lock && value->record_lock && value->module_locks==3);
    check_prefix(&value->exports,3,3,3);check_prefix(&value->records,3,3,3);check_prefix(&value->modules,3,3,3);
    assert(!value->export_bytes && !value->module_bytes && value->register_phase==3 && value->register_lock && value->register_hash && value->register_empty && value->register_callbacks);
    assert(value->message_phase==2 && value->message_chunks==1 && value->message_idle==1 && value->message_blocks==ERL_MESSAGE_BUF_SZ && value->message_bytes>0);
    read_empty_tables();
    if(CASE==361) {capture();erts_knytos_init_table_core();__real_abort();}
    if(CASE==376) {capture();erts_thr_progress_register_managed_thread(NULL,NULL,0,0);__real_abort();}
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    if(CASE!=362)ethr_event_set(&experiment.go);
    void *returned;assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    assert(experiment.message);void *owned=experiment.message;experiment.message=NULL;erts_free_message_ref(owned);
    read_empty_tables();
    struct erts_knytos_table_snapshot after;assert(erts_knytos_table_core_snapshot(&after)==0 && !memcmp(&after,&experiment.saved,sizeof(after)));
    struct erts_knytos_atom_snapshot atoms;assert(erts_knytos_atom_core_snapshot(&atoms)==0 && !memcmp(&atoms,&experiment.atoms,sizeof(atoms)));
    struct erts_knytos_progress_snapshot progress;assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
    struct erts_knytos_scheduler_snapshot layout;assert(erts_knytos_scheduler_snapshot(&layout)==0 && !memcmp(&layout,&experiment.layout,sizeof(layout)));
    struct erts_knytos_post_snapshot post;assert(erts_knytos_post_scheduler_snapshot(&post)==0 && !memcmp(&post,&experiment.post,sizeof(post)));
    struct erts_knytos_code_snapshot code;assert(erts_knytos_code_foundation_snapshot(&code)==0 && !memcmp(&code,&experiment.code,sizeof(code)));
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(experiment.set)==0);
    static const char message[]="ERTS TABLE CORE actual empty exports records modules registration message pool worker lookup fallback ownership and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.tables",19,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
