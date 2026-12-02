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
#include "erl_fun.h"
#include "erl_osenv.h"
#include "erl_global_literals.h"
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
#include "atom.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 378
#endif
extern const Export *erts_find_export_entry(Eterm,Eterm,unsigned,ErtsCodeIndex);
extern char *erts_ddll_error(int);
static struct {
    int argc,armed,fail_literal;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_bif_snapshot saved;
    struct erts_knytos_atom_snapshot atoms;
    struct erts_knytos_foundation_snapshot foundation;
    struct erts_knytos_table_snapshot tables;
    struct erts_knytos_progress_snapshot progress;
    struct erts_knytos_code_snapshot code;
    struct erts_knytos_post_snapshot post;
    struct erts_knytos_scheduler_snapshot layout;
    ErtsPollSet *set;ErtsSysFdType timer;
    ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
    Eterm filler;char flavor[16];
    /* Borrow from the common OS initializer's retained TMP owner. */
    const char *borrowed_flavor;
} experiment;
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    if(knytos_thread_is_startup()) {
        assert(erts_knytos_bif_core_snapshot(&experiment.saved)==0);
        assert(erts_knytos_progress_snapshot(&experiment.progress)==0);
    }
}
static void fill_literal_area(void)
{
    struct erts_knytos_foundation_snapshot v;assert(erts_knytos_foundation_snapshot(&v)==0);
    Uint words=v.literal_words_reserved-v.literal_words_used;assert(words>1);
    struct erl_off_heap_header **off;Eterm *p=erts_global_literal_allocate(words,&off);assert(!*off);
    p[0]=make_arityval(words-1);for(Uint i=1;i<words;++i)p[i]=NIL;
    experiment.filler=make_tuple(p);erts_global_literal_register(&experiment.filler);
    experiment.fail_literal=1;
}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__real_erts_knytos_literal_chunk_alloc(size_t);
void *__wrap_erts_knytos_literal_chunk_alloc(size_t);
void __real_os_flavor(char*,unsigned);
void __wrap_os_flavor(char*,unsigned);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject_allocation(ErtsAlcType_t type)
{
    if(experiment.armed && ((CASE==382 && type==ERTS_ALC_T_EXPORT)
        || (CASE==384 && type==ERTS_ALC_T_EXPORT_TABLE)
        || (CASE==385 && type==ERTS_ALC_T_ATOM) || (CASE==386 && type==ERTS_ALC_T_TMP))) {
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
void *__wrap_erts_knytos_literal_chunk_alloc(size_t size)
{
    if(experiment.armed && experiment.fail_literal) {capture();erts_alloc_enomem(ERTS_ALC_T_LITERAL,size);}
    return __real_erts_knytos_literal_chunk_alloc(size);
}
void __wrap_os_flavor(char *buffer,unsigned size)
{
    if(experiment.armed && CASE==394) {
        assert(buffer && size==1024);memset(buffer,0xcc,sizeof(experiment.flavor));
        experiment.borrowed_flavor=buffer;capture();__real_os_flavor(buffer,6);__real_abort();
    }
    __real_os_flavor(buffer,size);
    /* The actual predefined native atom needs no further literal; fill now
     * to reject the subsequent real OS tuple chunk, after common TMP release. */
    if(experiment.armed && CASE==387)fill_literal_area();
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==378)__real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    if(CASE==380 || CASE==393) {
        struct erts_knytos_bif_snapshot v;
        assert(!knytos_thread_is_startup() && erts_knytos_bif_core_ready());
        assert(erts_knytos_bif_core_phase()==UINT_MAX && erts_knytos_bif_core_snapshot(&v)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    } else {
        struct erts_knytos_bif_snapshot v;struct erts_knytos_progress_snapshot p;
        assert(erts_knytos_bif_core_snapshot(&v)==0 && !memcmp(&v,&experiment.saved,sizeof(v)));
        assert(erts_knytos_progress_snapshot(&p)==0 && !memcmp(&p,&experiment.progress,sizeof(p)));
        unsigned phase=CASE==381 || CASE==390 || CASE==391 ? 0 : (CASE>=382 && CASE<=387) || CASE==394 ? 1 : 3;
        assert(v.phase==phase);
        if(CASE==382)assert(!v.private_exports && !v.completed_traps && !v.entries[0] && !v.export_bytes);
        if(CASE==383)assert(v.private_exports==1 && !v.initialized_exports && !v.lambda_reservations && !v.lambdas && !v.hash_objects[0] && !v.entries[0] && v.export_bytes>0);
        if(CASE==384)assert(v.private_exports==1 && v.initialized_exports==1 && v.lambdas==1 && v.hash_objects[0]==1 && !v.entries[0] && !v.segments[0] && !v.completed_traps);
        if(CASE==385 || CASE==386 || CASE==387)assert(v.completed_traps==9 && v.entries[0]==9 && v.keys==17 && v.export_creation==1);
        if(CASE==385)assert(!v.os_phase && !v.os_temp_live);
        if(CASE==386)assert(v.os_phase==1 && !v.os_temp_live);
        if(CASE==387)assert(v.os_phase==3 && !v.os_temp_live);
        if(CASE==388)for(unsigned i=0;i<sizeof(experiment.flavor);++i)assert((unsigned char)experiment.flavor[i]==0xcc);
        if(CASE==394) {
            assert(v.os_phase==2 && v.os_temp_live && v.completed_traps==9 && experiment.borrowed_flavor);
            for(unsigned i=0;i<sizeof(experiment.flavor);++i)assert((unsigned char)experiment.borrowed_flavor[i]==0xcc);
        }
    }
    struct knytos_poll_result result;
    assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==380 || CASE==393) ? EINVAL : EAGAIN));
    static const char message[]="ERTS BIF CORE terminal rejection retains private exports shared fun literals hash prefixes OS temporaries literal locks and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS BIF CORE unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void inspect_metadata(void)
{
    assert(erts_knytos_bif_core_ready() && !erts_get_scheduler_data() && !BeamOpsAreInitialized());
    static const Eterm modules[]={am_erlang,am_erlang,am_erts_internal,am_erlang,am_erts_internal,am_erts_internal,am_erts_internal,am_erts_internal,am_erts_internal};
    static const Eterm names[]={am_alloc_info,am_alloc_sizes,am_gather_sched_wall_time_result,am_gather_gc_info_result,am_gather_io_bytes,am_gather_microstate_accounting_result,am_gather_system_check_result,am_is_process_alive,am_get_internal_state_blocked};
    static const unsigned arities[]={1,1,1,1,2,2,1,1,1};
    for(unsigned i=0;i<9;++i) {
        const Export *e=erts_knytos_bif_trap(i);assert(e && e->info.mfa.module==modules[i] && e->info.mfa.function==names[i] && e->info.mfa.arity==arities[i]);
        assert(erts_find_export_entry(modules[i],names[i],arities[i],0)==e && is_any_fun(e->lambda) && is_literal_ptr(e->lambda));
        assert(((ErlFunThing*)fun_val(e->lambda))->entry.exp==e && ((ErlFunThing*)fun_val(e->lambda))->thing_word==MAKE_FUN_HEADER(arities[i],0,1));
        assert(!e->trampoline.common.op && e->bif_number==-1 && !e->is_bif_traced && !e->info.gen_bp);
        for(unsigned ix=0;ix<ERTS_NUM_CODE_IX;++ix) {
            assert(erts_is_export_trampoline_active(e,ix));
            if(ix)assert(!erts_find_export_entry(modules[i],names[i],arities[i],ix));
        }
    }
    assert(!erts_knytos_bif_trap(9));
    static const Eterm keys[]={am_registered_name,am_current_function,am_initial_call,am_status,am_message_queue_len,am_links,am_dictionary,am_trap_exit,am_error_handler,am_priority,am_group_leader,am_total_heap_size,am_heap_size,am_stack_size,am_reductions,am_garbage_collection,am_suspending};
    Eterm list=(Eterm)erts_knytos_process_info_keys();
    for(unsigned i=0;i<17;++i) {assert(is_list(list));Eterm *p=list_val(list);assert(CAR(p)==keys[i]);list=CDR(p);}assert(is_nil(list));
    Eterm os=ERTS_GLOBAL_LIT_OS_TYPE,knytos;assert(erts_atom_get("knytos",6,&knytos,ERTS_ATOM_ENC_7BIT_ASCII));
    assert(is_literal_ptr(os) && is_tuple_arity(os,2));Eterm *tuple=tuple_val(os);assert(tuple[1]==knytos && tuple[2]==am_native);
    assert(ERTS_GLOBAL_LIT_OS_VERSION==am_undefined);
}
static void inspect_no_dynamic_loading(void)
{
    struct knytos_allocation_stats before,after;assert(knytos_allocation_stats(&before)==KNYTOS_OK);
    /* Non-resource sentinels. Unsupported paths must never adopt/access them. */
    void *output=(void*)(uintptr_t)0x1234,*borrowed=(void*)(uintptr_t)0x5678;ErtsSysDdllError error={0};char name[]="not-a-library";
    assert(erts_sys_ddll_open(name,&output,&error)==ERL_DE_ERROR_NO_DDLL_FUNCTIONALITY);
    assert(erts_sys_ddll_open_noext(name,&output,&error)==ERL_DE_ERROR_NO_DDLL_FUNCTIONALITY);
    assert(erts_sys_ddll_sym2(borrowed,"symbol",&output,&error)==ERL_DE_ERROR_NO_DDLL_FUNCTIONALITY);
    assert(erts_sys_ddll_vsym2(borrowed,"symbol","version",&output,&error)==ERL_DE_ERROR_NO_DDLL_FUNCTIONALITY);
    assert(erts_sys_ddll_load_driver_init(borrowed,&output)==ERL_DE_ERROR_NO_DDLL_FUNCTIONALITY);
    assert(erts_sys_ddll_load_nif_init(borrowed,&output,&error)==ERL_DE_ERROR_NO_DDLL_FUNCTIONALITY);
    assert(erts_sys_ddll_close2(borrowed,&error)==ERL_DE_ERROR_NO_DDLL_FUNCTIONALITY);
    assert(output==(void*)(uintptr_t)0x1234 && !error.str);
    assert(!strcmp(erts_ddll_error(ERL_DE_ERROR_NO_DDLL_FUNCTIONALITY),"DDLL functionality not available on this platform"));
    assert(knytos_allocation_stats(&after)==KNYTOS_OK && before.blocks==after.blocks && before.requested_bytes==after.requested_bytes);
}
static void *worker(void *payload)
{
    if(CASE==380 || CASE==393) {
        experiment.peer=ethr_get_ts_event();capture();ethr_event_set(&experiment.ready);
        if(CASE==380)erts_knytos_init_bif_core();
        else (void)erts_export_put(am_erlang,am_apply,2);
        __real_abort();
    }
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    inspect_metadata();inspect_no_dynamic_loading();os_flavor(experiment.flavor,sizeof(experiment.flavor));return payload;
}
int main(void)
{
    if(CASE!=378)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();init_atom_table();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    if(CASE==381) {capture();erts_knytos_init_bif_core();__real_abort();}
    erts_knytos_init_table_core();
    if(CASE==390) {capture();erts_bif_info_init();__real_abort();}
    if(CASE==391) {capture();erts_ddll_init();__real_abort();}
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0);
    Eterm value;assert(erts_atom_get("native",6,&value,ERTS_ATOM_ENC_7BIT_ASCII) && value==am_native && !erts_atom_get("knytos",6,&value,ERTS_ATOM_ENC_7BIT_ASCII));
    if(CASE==383)fill_literal_area();
    experiment.armed=(CASE>=382 && CASE<=387) || CASE==394;capture();erts_knytos_init_bif_core();experiment.armed=0;
    assert(erts_knytos_bif_core_snapshot(&experiment.saved)==0);
    struct erts_knytos_bif_snapshot *v=&experiment.saved;
    assert(v->phase==3 && v->info_phase==4 && v->completed_traps==9 && v->keys==17 && v->os_phase==5 && !v->os_temp_live && !v->os_version_available && v->ddll_phase==2);
    assert(v->export_creation==2 && v->private_exports==9 && v->initialized_exports==9 && v->lambda_reservations==9 && v->lambdas==9 && v->export_bytes>0);
    assert(v->hash_objects[0]==9 && v->entries[0]==9 && v->segments[0]==1);
    for(unsigned i=1;i<3;++i)assert(!v->hash_objects[i] && !v->entries[i] && !v->segments[i]);
    inspect_metadata();inspect_no_dynamic_loading();
    assert(erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && experiment.atoms.entries==1151);
    assert(erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    if(CASE==379) {capture();erts_knytos_init_bif_core();__real_abort();}
    if(CASE==389) {capture();erts_thr_progress_register_managed_thread(NULL,NULL,0,0);__real_abort();}
    memset(experiment.flavor,0xcc,sizeof(experiment.flavor));
    if(CASE==388) {capture();os_flavor(experiment.flavor,6);__real_abort();}
    if(CASE==392) {capture();(void)erts_export_put(am_erlang,am_alloc_info,1);__real_abort();}
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    if(CASE!=380 && CASE!=393)ethr_event_set(&experiment.go);
    void *returned;assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    assert(!memcmp(experiment.flavor,"native",7));for(unsigned i=7;i<sizeof(experiment.flavor);++i)assert((unsigned char)experiment.flavor[i]==0xcc);
    struct erts_knytos_bif_snapshot after;assert(erts_knytos_bif_core_snapshot(&after)==0 && !memcmp(&after,&experiment.saved,sizeof(after)));
    struct erts_knytos_atom_snapshot atoms;assert(erts_knytos_atom_core_snapshot(&atoms)==0 && !memcmp(&atoms,&experiment.atoms,sizeof(atoms)));
    struct erts_knytos_foundation_snapshot foundation;assert(erts_knytos_foundation_snapshot(&foundation)==0 && !memcmp(&foundation,&experiment.foundation,sizeof(foundation)));
    struct erts_knytos_table_snapshot tables;assert(erts_knytos_table_core_snapshot(&tables)==0 && !memcmp(&tables,&experiment.tables,sizeof(tables)));
    struct erts_knytos_progress_snapshot progress;assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
    struct erts_knytos_scheduler_snapshot layout;assert(erts_knytos_scheduler_snapshot(&layout)==0 && !memcmp(&layout,&experiment.layout,sizeof(layout)));
    struct erts_knytos_post_snapshot post;assert(erts_knytos_post_scheduler_snapshot(&post)==0 && !memcmp(&post,&experiment.post,sizeof(post)));
    struct erts_knytos_code_snapshot code;assert(erts_knytos_code_foundation_snapshot(&code)==0 && !memcmp(&code,&experiment.code,sizeof(code)));
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(experiment.set)==0);
    static const char message[]="ERTS BIF CORE actual startup exports shared fun literals process info native OS identity disabled DLL paths worker reads and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.bifs",17,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
