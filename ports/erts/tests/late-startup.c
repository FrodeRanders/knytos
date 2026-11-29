/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "knytos.h"
#include "config.h"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
#include "sys.h"
#include "global.h"
#define GET_ERL_ALLOC_UTIL_IMPL
#include "erl_alloc_util.h"
#include "erl_cpu_topology.h"
#include "erl_msacc.h"
#include "erl_thr_progress.h"
#include "erts_alloc_bootstrap.h"
#include "erts_poll_native.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 227
#endif
static int armed, reject_resize;
static unsigned reports, locks, destroyed, late_calls, keys, resize_rejections;
static uint64_t retained, retained_std, std_before_late;
static struct erts_knytos_late_snapshot saved;
static ethr_late_init_data callbacks;
static ethr_tsd_key accounting_key;
static ErtsPollSet *set;
static ErtsSysFdType timer;
static ethr_event ready, go;
/* Peer borrows end after the producer call returns, then exact join. */
static ethr_ts_event *peer;
static unsigned char *payload;
static char diagnostic[241];

static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats)==KNYTOS_OK);return stats.blocks;
}
static Allctr_t *allocator(ErtsAlcType_t type)
{
    /* Test-only borrow of the real local-profile allocator, never adopted or
     * replaced. No outstanding allocator call encloses this observation. */
    ErtsAllocatorInfo_t *info=&erts_allctrs_info[ERTS_ALC_T2A(type)];
    assert(info->enabled && info->alloc_util && !info->thr_spec && info->extra);
    return info->extra;
}
static uint64_t used(ErtsAlcType_t type)
{
    AllctrSize_t size;erts_alcu_current_size(allocator(type),&size,NULL,0);return size.blocks;
}
static void capture(void)
{
    retained=blocks();retained_std=used(ERTS_ALC_T_ETHR_STD);
    assert(erts_knytos_late_snapshot(&saved)==0);
}

int __real_ethr_late_init(ethr_late_init_data *);
int __wrap_ethr_late_init(ethr_late_init_data *);
void __real_erts_early_init_cpu_topology(int,int*,int,int*,int,int*,int);
void __wrap_erts_early_init_cpu_topology(int,int*,int,int*,int,int*,int);
struct knytos_event *__real_knytos_event_create(void);
struct knytos_event *__wrap_knytos_event_create(void);
int __real_ethr_rwmutex_init_opt(ethr_rwmutex *,ethr_rwmutex_opt *);
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *,ethr_rwmutex_opt *);
int __real_ethr_rwmutex_destroy(ethr_rwmutex *);
int __wrap_ethr_rwmutex_destroy(ethr_rwmutex *);
int __real_ethr_tsd_key_create(ethr_tsd_key *,char *);
int __wrap_ethr_tsd_key_create(ethr_tsd_key *,char *);
void *__real_erts_sys_realloc(ErtsAlcType_t,void *,void *,Uint);
void *__wrap_erts_sys_realloc(ErtsAlcType_t,void *,void *,Uint);
int32_t __real_knytos_console_write(const void *,size_t);
int32_t __wrap_knytos_console_write(const void *,size_t);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);

int __wrap_ethr_late_init(ethr_late_init_data *data)
{
    assert(data && data->main_threads==1 && !data->reader_groups);
    callbacks=*data;++late_calls;std_before_late=used(ERTS_ALC_T_ETHR_STD);
    return __real_ethr_late_init(data);
}
void __wrap_erts_early_init_cpu_topology(int sched,int *main,int max_readers,int *readers,
                                       int max_counters,int *counters,int skip)
{
    if (armed && CASE==230) {capture();sched=INT_MAX;}
    __real_erts_early_init_cpu_topology(sched,main,max_readers,readers,max_counters,counters,skip);
}
struct knytos_event *__wrap_knytos_event_create(void)
{
    if (armed && CASE==231) {
        assert(used(ERTS_ALC_T_ETHR_STD)>std_before_late);
        capture();retained_std=std_before_late;return NULL;
    }
    return __real_knytos_event_create();
}
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *lock,ethr_rwmutex_opt *options)
{
    if (armed && ((CASE==232 && !locks) || (CASE==233 && locks==1))) {
        capture();return ENOMEM;
    }
    int status=__real_ethr_rwmutex_init_opt(lock,options);
    if (armed && !status) ++locks;
    return status;
}
int __wrap_ethr_rwmutex_destroy(ethr_rwmutex *lock)
{
    if (armed) ++destroyed;
    return __real_ethr_rwmutex_destroy(lock);
}
int __wrap_ethr_tsd_key_create(ethr_tsd_key *key,char *name)
{
    int accounting=name && !strcmp(name,"erts_msacc_key");
    if (armed && accounting && CASE==234) {capture();return EAGAIN;}
    int status=__real_ethr_tsd_key_create(key,name);
    if (armed && accounting && !status) {accounting_key=*key;++keys;}
    return status;
}
void *__wrap_erts_sys_realloc(ErtsAlcType_t type,void *extra,void *p,Uint size)
{
    if (reject_resize) {++resize_rejections;return NULL;}
    return __real_erts_sys_realloc(type,extra,p,size);
}
int32_t __wrap_knytos_console_write(const void *p,size_t size)
{
    if (size>=7 && !memcmp(p,"[erts] ",7)) {
        assert(size<=240);memcpy(diagnostic,p,size);diagnostic[size]=0;++reports;
    }
    return __real_knytos_console_write(p,size);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;
    if (observing++ || CASE==227) __real_abort();
    assert(reports==1 && !destroyed && blocks()==retained && used(ERTS_ALC_T_ETHR_STD)==retained_std);
    if (CASE!=229) {
        struct erts_knytos_late_snapshot current;
        assert(erts_knytos_late_snapshot(&current)==0 && !memcmp(&current,&saved,sizeof(current)));
        struct knytos_poll_result result;
        assert(erts_knytos_poll_result(set,timer,&result)==EAGAIN);
    } else assert(peer && (peer->iflgs&ETHR_TS_EV_BUSY) && payload && payload[0]==0x31);
    if (CASE==230) assert(saved.phase==1 && !saved.topology_phase && !late_calls && !locks);
    else if (CASE==231) assert(saved.phase==3 && saved.topology_phase==2 && !locks && !ethr_no_used_tse());
    else if (CASE==232) assert(saved.phase==4 && !saved.msacc_phase && !locks && ethr_no_used_tse()==1);
    else if (CASE==233) assert(saved.phase==5 && saved.msacc_phase==1 && !saved.msacc_lock_prepared && locks==1);
    else if (CASE==234) assert(saved.phase==5 && saved.msacc_phase==1 && saved.msacc_lock_prepared && !keys && locks==2);
    else if (CASE==235) assert(!saved.phase && !saved.topology_phase && !late_calls && !locks);
    else assert(saved.phase==6 && saved.msacc_phase==2 && locks==2 && keys==1 && accounting_key);
    const char *operation=CASE==230 ? "function=prepare native CPU topology" :
        CASE==231 ? "function=complete initialization of thread librar... error=12" :
        (CASE==232 || CASE==233) ? "function=initialize rwmutex" :
        CASE==234 ? "function=create thread specific data key" :
        CASE==236 ? "function=prepare native microstate accounting" : "function=complete native early startup";
    assert(strstr(diagnostic,operation));
    static const char message[]="ERTS LATE STARTUP terminal rejection retains complete topology thread event lock and key prefix PASS\n";
    assert(__real_knytos_console_write(message,sizeof(message)-1)==KNYTOS_OK);__real_abort();
}
static void finalizer(void)
{
    static const char message[]="ERTS LATE STARTUP unexpected finalizer\n";
    __real_knytos_console_write(message,sizeof(message)-1);
}
static void check(const unsigned char *p,size_t size,unsigned char value)
{
    for (size_t n=0;n<size;++n) assert(p[n]==value);
}
static void exercise(ethr_memory_allocator memory,ErtsAlcType_t type)
{
    assert(memory.alloc && memory.realloc && memory.free);
    uint64_t before=used(type);
    unsigned char *p=memory.alloc(128);assert(p);memset(p,0x6a,128);
    p=memory.realloc(p,512);assert(p);check(p,128,0x6a);
    uint64_t small=used(type);
    assert(!memory.realloc(p,SIZE_MAX) && used(type)==small);check(p,128,0x6a);
    memory.free(p);assert(used(type)==before);
    /* Long-lived allocation intentionally disables SBCs. Exercise the real
     * bounded SBC provider rejection on the standard family only; each family
     * above already rejects an unrepresentable resize without losing data. */
    if (type!=ERTS_ALC_T_ETHR_STD) return;
    assert(allocator(type)->sbc_threshold<=1024*1024);
    p=memory.alloc(1024*1024);assert(p);memset(p,0x6a,1024*1024);
    uint64_t accepted=used(type);unsigned failures=resize_rejections;
    reject_resize=1;assert(!memory.realloc(p,2*1024*1024));reject_resize=0;
    assert(resize_rejections>failures && used(type)==accepted);check(p,1024*1024,0x6a);
    p=memory.realloc(p,2*1024*1024);assert(p);check(p,1024*1024,0x6a);memory.free(p);
    assert(used(type)==before);
}
static void *worker(void *argument)
{
    assert(argument==payload && !ethr_tsd_get(accounting_key) && !strcmp(erl_errno_id(EINVAL),"einval"));
    check(payload,1024,0x31);
    peer=ethr_get_ts_event();assert(peer && (peer->iflgs&ETHR_TS_EV_BUSY));
    ethr_event_set(&ready);assert(ethr_event_wait(&peer->event)==0);
    /* Keep the borrowed TSE alive until main's producer call has returned. */
    assert(ethr_event_wait(&go)==0);
    if (CASE==229) {erts_knytos_late_startup();__real_abort();}
    payload[0]=0x9d;ethr_leave_ts_event(peer);return argument;
}
int main(void)
{
    assert(!blocks());if (CASE!=227) assert(atexit(finalizer)==0);
    erts_knytos_bootstrap_allocators();erts_knytos_init_check_io();
    set=erts_knytos_check_io_pollset();assert(set && erts_knytos_poll_timer(set,5000,&timer)==0);
    if (CASE==235) {armed=1;capture();erts_knytos_late_startup();__real_abort();}
    erts_knytos_init_progress();armed=1;
    erts_knytos_late_startup();capture();
    assert(erts_knytos_late_startup_ready() && saved.phase==6 && saved.topology_phase==2 && saved.counter_phase==2);
    assert(saved.max_reader_groups==64 && saved.max_counter_groups==256);
    assert(saved.main_threads==1 && !saved.reader_groups && saved.counter_groups==1 && saved.counter_slots==2);
    assert(saved.cpu_configured<0 && saved.cpu_online<0 && saved.cpu_available<0 && saved.cpu_quota<0 && !saved.topology_entries);
    assert(saved.msacc_phase==2 && saved.msacc_lock_prepared && saved.msacc_key_published && !saved.msacc_enabled);
    assert(late_calls==1 && locks==2 && keys==1 && accounting_key && !ethr_tsd_get(accounting_key));
    if (CASE==228) {erts_knytos_late_startup();__real_abort();}
    if (CASE==236) {erts_msacc_early_init();__real_abort();}
    armed=0;
    exercise(callbacks.mem.std,ERTS_ALC_T_ETHR_STD);
    exercise(callbacks.mem.sl,ERTS_ALC_T_ETHR_SL);
    exercise(callbacks.mem.ll,ERTS_ALC_T_ETHR_LL);
    assert(ethr_no_used_tse()==1 && ethr_set_main_thr_status(1,1)==0);
    ethr_ts_event *mine=ethr_get_ts_event();assert(knytos_ethr_ts_events_clear()==EBUSY);ethr_leave_ts_event(mine);
    payload=callbacks.mem.ll.alloc(1024);assert(payload);memset(payload,0x31,1024);
    uint64_t standard_before=used(ERTS_ALC_T_ETHR_STD);
    assert(ethr_event_init(&ready)==0 && ethr_event_init(&go)==0);
    ethr_tid tid;assert(ethr_thr_create(&tid,worker,payload,NULL)==0);
    assert(ethr_event_wait(&ready)==0 && ethr_no_used_tse()==2 && used(ERTS_ALC_T_ETHR_STD)>standard_before);
    if (CASE==229) {capture();armed=1;}
    ethr_event_set(&peer->event);ethr_event_set(&go);
    void *returned;assert(ethr_thr_join(tid,&returned)==0 && returned==payload);
    assert(ethr_event_destroy(&ready)==0 && ethr_event_destroy(&go)==0);
    assert(used(ERTS_ALC_T_ETHR_STD)==standard_before && ethr_no_used_tse()==1);
    assert(payload[0]==0x9d);check(payload+1,1023,0x31);callbacks.mem.ll.free(payload);payload=NULL;
    assert(!erts_thr_progress_data() && !erts_get_scheduler_data());
    assert(knytos_ethr_threads_shutdown()==0 && ethr_set_main_thr_status(0,0)==0 && knytos_ethr_ts_events_clear()==0);
    assert(!ethr_no_used_tse() && erts_knytos_poll_close(set)==0);
    static const char message[]="ERTS LATE STARTUP actual CPU fallback global allocator callbacks thread events errno and microstate early setup PASS";
    uint32_t truncated=77;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.late",17,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
