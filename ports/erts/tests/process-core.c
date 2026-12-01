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
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 287
#endif
static struct {
    int argc,armed;
    unsigned mutex_calls;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_process_snapshot saved;
    ErtsPollSet *set;
    ErtsSysFdType timer;
    ethr_event ready,go;
    ethr_tid tid;
    ethr_ts_event *peer;
    unsigned char seen[2048];
} experiment;
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    if(knytos_thread_is_startup()) assert(erts_knytos_process_core_snapshot(&experiment.saved)==0);
}
void *__real_erts_alloc_permanent_aligned(ErtsAlcType_t,Uint,Uint);
void *__wrap_erts_alloc_permanent_aligned(ErtsAlcType_t,Uint,Uint);
int __real_ethr_mutex_init(ethr_mutex*);
int __wrap_ethr_mutex_init(ethr_mutex*);
int __real_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
int __real_ethr_install_exit_handler(void (*)(void));
int __wrap_ethr_install_exit_handler(void (*)(void));
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
void *__wrap_erts_alloc_permanent_aligned(ErtsAlcType_t type,Uint size,Uint alignment)
{
    if(experiment.armed && ((CASE==293 && type==ERTS_ALC_T_PRE_ALLOC_DATA && erts_knytos_process_phase()==2)
        || (CASE==295 && type==ERTS_ALC_T_PROC_TABLE))) {capture();erts_alloc_enomem(type,size);}
    return __real_erts_alloc_permanent_aligned(type,size,alignment);
}
int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    if(experiment.armed && erts_knytos_process_phase()==1) {
        ++experiment.mutex_calls;
        if(CASE==291 && experiment.mutex_calls==ERTS_NO_OF_PIX_LOCKS) {capture();return ENOMEM;}
    }
    return __real_ethr_mutex_init(mutex);
}
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *mutex,ethr_rwmutex_opt *options)
{
    if(experiment.armed && CASE==294 && erts_knytos_process_phase()==3) {capture();return ENOMEM;}
    return __real_ethr_rwmutex_init_opt(mutex,options);
}
int __wrap_ethr_install_exit_handler(void (*handler)(void))
{
    if(experiment.armed && CASE==292 && erts_knytos_process_phase()==1) {capture();return ENOMEM;}
    return __real_ethr_install_exit_handler(handler);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==287 || CASE==288) __real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    if(CASE==290) {
        assert(!knytos_thread_is_startup() && erts_knytos_process_core_ready());
        struct erts_knytos_process_snapshot unused;
        assert(erts_knytos_process_core_phase()==UINT_MAX && erts_knytos_process_core_snapshot(&unused)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    } else {
        struct erts_knytos_process_snapshot value;
        assert(erts_knytos_process_core_snapshot(&value)==0 && !memcmp(&value,&experiment.saved,sizeof(value)));
        assert(value.phase==((CASE==289 || CASE==298) ? 3u : CASE>=291 && CASE<=295 ? 2u : 0u));
        if(CASE>=291 && CASE<=295) {
            assert(value.misc==2 && value.process==(CASE<=292 ? 1u : CASE==293 ? 2u : 3u));
            assert(value.pix_locks==(CASE==291 ? ERTS_NO_OF_PIX_LOCKS-1 : ERTS_NO_OF_PIX_LOCKS));
            assert(value.exit_handler==(CASE>=293));
            assert(value.proclist_pool==(CASE>=294));
            assert(value.table==(CASE==294 ? 1u : CASE==295 ? 2u : 0u));
            assert(value.table_lock==(CASE==295) && !value.table_owner);
        }
    }
    if(experiment.set) {
        struct knytos_poll_result result;
        assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==(CASE==290 ? EINVAL : EAGAIN));
    }
    static const char message[]="ERTS PROCESS CORE terminal rejection retains accepted index locks callback pool table policy and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS PROCESS CORE unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void inspect_empty_table(void)
{
    unsigned max=CASE==288 ? 1024 : 2048;
    assert(erts_knytos_process_core_ready() && erts_ptab_initialized(&erts_proc));
    assert(erts_ptab_max(&erts_proc)==(int)max && !erts_ptab_count(&erts_proc));
    assert(erts_ptab_mem_size(&erts_proc)==max*(sizeof(erts_atomic_t)+sizeof(erts_atomic32_t)));
    assert(erts_proc.r.o.free_id_data && erts_proc.r.o.atomic_refc && !erts_proc.r.o.release_element);
    assert(erts_proc.r.o.invalid_element==(ErtsPTabElementCommon*)&erts_invalid_process.common);
    memset(experiment.seen,0,sizeof(experiment.seen));
    erts_ptab_rlock(&erts_proc);
    for(unsigned i=0;i<max;++i) {
        assert(erts_atomic_read_nob(&erts_proc.r.o.tab[i])==ERTS_AINT_NULL);
        erts_aint_t data=erts_atomic_read_nob(&erts_proc.r.o.free_id_data[i]);
        assert(data>=0 && (UWord)data<max && (UWord)data!=erts_proc.r.o.invalid_data && !experiment.seen[data]);
        experiment.seen[data]=1;
    }
    for(unsigned i=0;i<max;++i) assert(experiment.seen[i]);
    erts_ptab_runlock(&erts_proc);
    assert(!erts_proc.list.data.deleted.start && !erts_proc.list.data.deleted.end);
    erts_mtx_lock(&erts_pix_locks[0].u.mtx);erts_mtx_unlock(&erts_pix_locks[0].u.mtx);
    erts_mtx_lock(&erts_pix_locks[ERTS_NO_OF_PIX_LOCKS-1].u.mtx);erts_mtx_unlock(&erts_pix_locks[ERTS_NO_OF_PIX_LOCKS-1].u.mtx);
}
static void *worker(void *payload)
{
    if(CASE==290) {
        experiment.peer=ethr_get_ts_event();capture();ethr_event_set(&experiment.ready);
        erts_knytos_init_process_core(-1,1025,0);__real_abort();
    }
    assert(erts_knytos_process_core_ready());
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    inspect_empty_table();
    assert(erts_get_native_filename_encoding()==(CASE==288 ? ERL_FILENAME_LATIN1 : ERL_FILENAME_UTF8));
    return payload;
}
int main(void)
{
    if(CASE!=287 && CASE!=288) assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i) experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    if(CASE==296) {capture();erts_knytos_init_process_core(-1,1025,0);__real_abort();}
    if(CASE==299) {capture();erts_set_user_requested_filename_encoding(ERL_FILENAME_UNKNOWN,ERL_FILENAME_WARNING_WARNING);__real_abort();}
    erts_knytos_init_vm_foundation();
    if(CASE==297) {capture();erts_knytos_init_process_core(-1,INT_MAX,1);__real_abort();}
    if(CASE==288) {
        erts_set_user_requested_filename_encoding(ERL_FILENAME_LATIN1,ERL_FILENAME_WARNING_IGNORE);
        erts_set_printable_characters(ERL_PRINTABLE_CHARACTERS_UNICODE);
    }
    experiment.armed=1;capture();erts_knytos_init_process_core(-1,CASE==288 ? 1024 : 1025,0);experiment.armed=0;
    assert(erts_knytos_process_core_snapshot(&experiment.saved)==0);
    assert(experiment.saved.phase==3 && experiment.saved.misc==2 && experiment.saved.process==4 && experiment.saved.pix==2);
    assert(experiment.saved.pix_locks==1024 && experiment.saved.exit_handler && !experiment.saved.exit_callbacks);
    assert(experiment.saved.proclist_pool && experiment.saved.proclist_threads==1 && experiment.saved.proclist_free_blocks==200 && experiment.saved.proclist_bytes);
    assert(experiment.saved.table==4 && experiment.saved.table_lock && experiment.saved.table_owner && !experiment.saved.table_count);
    assert(!experiment.saved.last_reductions && !experiment.saved.last_exact_reductions);
    assert(erts_get_filename_warning_type()==(CASE==288 ? ERL_FILENAME_WARNING_IGNORE : ERL_FILENAME_WARNING_WARNING));
    assert(erts_get_printable_characters()==(CASE==288 ? ERL_PRINTABLE_CHARACTERS_UNICODE : ERL_PRINTABLE_CHARACTERS_LATIN1));
    if(CASE==289) {capture();erts_knytos_init_process_core(-1,1025,0);__real_abort();}
    if(CASE==298) {capture();erts_set_printable_characters(ERL_PRINTABLE_CHARACTERS_UNICODE);__real_abort();}
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0);
    assert(ethr_event_wait(&experiment.ready)==0);
    if(CASE!=290) ethr_event_set(&experiment.go);
    void *returned;assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    inspect_empty_table();
    experiment.saved.exit_callbacks=1;
    struct erts_knytos_process_snapshot after;assert(erts_knytos_process_core_snapshot(&after)==0 && !memcmp(&after,&experiment.saved,sizeof(after)));
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(experiment.set)==0);
    static const char message[]="ERTS PROCESS CORE actual filename policy process locks exit callback pool empty table free identifiers and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.process",20,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
