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
#include "erl_thr_progress.h"
#include "erl_time.h"
#include "erl_sched_spec_pre_alloc.h"
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
#include "erts_time_core.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 266
#endif

/* Runtime owns the constructor graph. This experiment retains its borrowed
 * pollset, timer tokens, worker gate/TSE/payload and saved accounting together.
 * A source token names a timer owned by the pollset; it is no raw capability. */
static struct {
    int argc, armed, reject_wait, trace_deadline;
    unsigned timed_waits;
    int64_t first_wait_ms, last_wait_ms;
    unsigned pool_calls, mutex_calls, rwlock_calls;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_time_snapshot time;
    ErtsPollSet *set;
    ErtsSysFdType retained_timer;
    ethr_event ready;
    ethr_tid worker;
    ethr_ts_event *peer;
    char payload[32];
} experiment;

static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained) == KNYTOS_OK);
    if (knytos_thread_is_startup()) assert(erts_knytos_time_snapshot(&experiment.time) == 0);
}
static void finalizer(void)
{
    static const char text[] = "ERTS TIME CORE unexpected finalizer\n";
    knytos_console_write(text, sizeof(text)-1);
}
erts_sspa_data_t *__real_erts_sspa_create(size_t,int,int,const char*);
erts_sspa_data_t *__wrap_erts_sspa_create(size_t,int,int,const char*);
int __real_ethr_mutex_init(ethr_mutex*);
int __wrap_ethr_mutex_init(ethr_mutex*);
int __real_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
int32_t __real_knytos_pollset_wait(struct knytos_pollset*,int64_t,struct knytos_poll_result*);
int32_t __wrap_knytos_pollset_wait(struct knytos_pollset*,int64_t,struct knytos_poll_result*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);

erts_sspa_data_t *__wrap_erts_sspa_create(size_t size,int blocks,int threads,const char *name)
{
    if (experiment.armed) {
        ++experiment.pool_calls;
        if ((CASE==270 && experiment.pool_calls==1) || (CASE==271 && experiment.pool_calls==2)) {
            capture(); erts_thr_fatal_error(ENOMEM,"inject native timer pool admission rejection");
        }
    }
    return __real_erts_sspa_create(size,blocks,threads,name);
}
int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    if (experiment.armed) {
        ++experiment.mutex_calls;
        if (CASE==272) {capture();return ENOMEM;}
    }
    return __real_ethr_mutex_init(mutex);
}
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *mutex,ethr_rwmutex_opt *options)
{
    if (experiment.armed) {
        ++experiment.rwlock_calls;
        if (CASE==273) {capture();return ENOMEM;}
    }
    return __real_ethr_rwmutex_init_opt(mutex,options);
}
int32_t __wrap_knytos_pollset_wait(struct knytos_pollset *set,int64_t milliseconds,struct knytos_poll_result *result)
{
    if (experiment.reject_wait) {
        assert(milliseconds>0); experiment.reject_wait=0;
        return KNYTOS_WAIT_REJECTED;
    }
    if (experiment.trace_deadline) {
        assert(milliseconds>=0);
        if (!experiment.timed_waits++) experiment.first_wait_ms=milliseconds;
        else assert(milliseconds<=experiment.last_wait_ms);
        experiment.last_wait_ms=milliseconds;
    }
    return __real_knytos_pollset_wait(set,milliseconds,result);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;
    if (observing++ || CASE==266) __real_abort();
    struct knytos_allocation_stats now;
    assert(knytos_allocation_stats(&now)==KNYTOS_OK);
    assert(now.requested_bytes==experiment.retained.requested_bytes && now.blocks==experiment.retained.blocks);
    if (CASE==268) {
        assert(!knytos_thread_is_startup() && erts_knytos_time_core_phase()==UINT_MAX);
        assert(erts_knytos_time_core_ready() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
        assert(!strcmp(experiment.payload,"retained time worker"));
    } else {
        struct erts_knytos_time_snapshot value;
        assert(erts_knytos_time_snapshot(&value)==0 && !memcmp(&value,&experiment.time,sizeof(value)));
        unsigned core = CASE==267 || CASE==275 || CASE==276 ? 2 : CASE>=270 && CASE<=273 ? 1 : 0;
        assert(value.core_phase==core);
        assert(value.system_phase==(CASE==269 ? 0u : 2u));
        assert(value.supervisor_phase==(core==2 ? 2u : core==1 ? 1u : 0u));
        unsigned pools = CASE==270 ? 1 : CASE==271 ? 2 : core ? 3 : 0;
        assert(value.timer_phase==pools && !value.monitors);
    }
    if (experiment.set) {
        struct knytos_poll_result result, original;
        memset(&result,0xa5,sizeof(result));original=result;
        if (knytos_thread_is_startup())
            assert(erts_knytos_poll_result(experiment.set,experiment.retained_timer,&result)==EAGAIN);
        else
            assert(erts_knytos_poll_result(experiment.set,experiment.retained_timer,&result)==EINVAL);
        assert(!memcmp(&result,&original,sizeof(result)));
    }
    static const char text[]="ERTS TIME CORE terminal rejection retains accepted pools locks clock graph sources and original backing PASS\n";
    knytos_console_write(text,sizeof(text)-1);__real_abort();
}
static ErtsMonotonicTime deadline(unsigned milliseconds)
{
    return erts_get_monotonic_time(NULL)+ERTS_MSEC_TO_MONOTONIC(milliseconds);
}
static void *worker(void *payload)
{
    assert(payload==experiment.payload && erts_knytos_time_core_ready());
    if (CASE==268) {
        experiment.peer=ethr_get_ts_event(); capture();ethr_event_set(&experiment.ready);
        erts_knytos_init_time_core();__real_abort();
    }
    ErtsMonotonicTime before=erts_get_monotonic_time(NULL);
    for (unsigned n=0;n<64;++n) {
        ErtsMonotonicTime after=erts_get_monotonic_time(NULL);assert(after>=before);before=after;
        Uint mega,sec,micro; get_now(&mega,&sec,&micro);
        assert(mega && sec<1000000 && micro<1000000);
    }
    erts_poll_interrupt(experiment.set,1);
    return payload;
}
static void finite_waits(void)
{
    ErtsPollResFd events[2], saved[2];memset(events,0xa5,sizeof(events));memcpy(saved,events,sizeof(events));
    int length=2;
    assert(erts_poll_wait(experiment.set,events,&length,(ErtsThrPrgrData*)(uintptr_t)1,deadline(10))==ENOTSUP);
    assert(length==2 && !memcmp(events,saved,sizeof(events)));
    assert(erts_poll_wait(experiment.set,events,&length,NULL,deadline(100))==EINTR && !length);
    assert(!memcmp(events,saved,sizeof(events)));
    erts_poll_interrupt(experiment.set,0);
    length=2;
    experiment.reject_wait=1;
    assert(erts_poll_wait(experiment.set,events,&length,NULL,deadline(100))==ENOMEM);
    assert(!experiment.reject_wait && length==2 && !memcmp(events,saved,sizeof(events)));
    /* Accepted unselected timers create unrelated CQ wakes. The absolute
     * deadline stays fixed; timeout does not cancel the earlier long timer. */
    ErtsSysFdType hidden[3];
    for (unsigned i=0;i<3;++i) assert(erts_knytos_poll_timer(experiment.set,5+5*i,&hidden[i])==0);
    ErtsMonotonicTime end=deadline(40);
    experiment.trace_deadline=1;
    assert(erts_poll_wait(experiment.set,events,&length,NULL,end)==ETIMEDOUT && !length);
    experiment.trace_deadline=0;
    assert(experiment.timed_waits>=4 && experiment.last_wait_ms<experiment.first_wait_ms);
    assert(erts_get_monotonic_time(NULL)>=end && !memcmp(events,saved,sizeof(events)));
    struct knytos_poll_result result;
    assert(erts_knytos_poll_result(experiment.set,experiment.retained_timer,&result)==EAGAIN);
    for (unsigned i=0;i<3;++i) {
        assert(erts_knytos_poll_result(experiment.set,hidden[i],&result)==0 && result.status==KNYTOS_OK);
        assert(erts_knytos_poll_source_close(experiment.set,hidden[i])==0);
    }
    length=2;
    assert(erts_poll_wait(experiment.set,events,&length,NULL,erts_get_monotonic_time(NULL)-1)==ETIMEDOUT && !length);
    ErtsSysFdType visible;
    assert(erts_knytos_poll_timer(experiment.set,10,&visible)==0);
    int wake=1;assert(erts_poll_control(experiment.set,visible,ERTS_POLL_OP_ADD,ERTS_POLL_EV_IN,&wake)==ERTS_POLL_EV_IN && !wake);
    length=2;assert(erts_poll_wait(experiment.set,events,&length,NULL,deadline(200))==0 && length==1);
    assert(ERTS_POLL_RES_GET_FD(&events[0])==visible && ERTS_POLL_RES_GET_EVTS(&events[0])==ERTS_POLL_EV_IN);
    assert(erts_knytos_poll_result(experiment.set,visible,&result)==0 && result.status==KNYTOS_OK);
    assert(erts_poll_control(experiment.set,visible,ERTS_POLL_OP_DEL,0,&wake)==0 && !wake);
    assert(erts_knytos_poll_source_close(experiment.set,visible)==0);
    assert(erts_knytos_poll_source_close(experiment.set,experiment.retained_timer)==0);
}
int main(void)
{
    if (CASE!=266) assert(atexit(finalizer)==0);
    if (CASE==269) {capture();erts_knytos_init_time_core();__real_abort();}
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for (unsigned i=0;i<count;++i) experiment.argv[i]=(char*)profile[i];
    experiment.argc=(int)count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    experiment.set=erts_knytos_check_io_pollset();
    assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.retained_timer)==0);
    if (CASE==274) {capture();erts_init_time_sup(1,ERTS_MULTI_TIME_WARP_MODE);__real_abort();}
    capture();experiment.armed=1;
    erts_knytos_init_time_core();
    experiment.armed=0;
    assert(erts_knytos_time_core_ready() && experiment.pool_calls==2);
    assert(erts_knytos_time_snapshot(&experiment.time)==0);
    assert(experiment.time.core_phase==2 && experiment.time.system_phase==2 && experiment.time.supervisor_phase==2 && experiment.time.timer_phase==3);
    assert(experiment.time.correction==1 && experiment.time.warp_mode==ERTS_MULTI_TIME_WARP_MODE);
    assert(experiment.time.monotonic_unit==1000000000 && experiment.time.monotonic_resolution && experiment.time.system_resolution);
    assert(experiment.time.initial_monotonic+experiment.time.monotonic_offset==ERTS_MONOTONIC_BEGIN);
    assert(ERTS_MONOTONIC_BEGIN+experiment.time.time_offset==experiment.time.initial_system);
    if (CASE==267) {capture();erts_knytos_init_time_core();__real_abort();}
    if (CASE==275) {capture();erts_monitor_time_offset(NULL);__real_abort();}
    if (CASE==276) {capture();erts_demonitor_time_offset(NULL);__real_abort();}
    strcpy(experiment.payload,"retained time worker");
    assert(ethr_event_init(&experiment.ready)==0 && ethr_thr_create(&experiment.worker,worker,experiment.payload,NULL)==0);
    if (CASE==268) assert(ethr_event_wait(&experiment.ready)==0);
    void *returned;assert(ethr_thr_join(experiment.worker,&returned)==0 && returned==experiment.payload);
    assert(CASE==266 && ethr_event_destroy(&experiment.ready)==0);
    ErtsMonotonicTime total,difference;
    erts_wall_clock_elapsed_both(&total,&difference);assert(total>=0 && difference>=0);
    finite_waits();
    struct erts_knytos_time_snapshot after;
    assert(erts_knytos_time_snapshot(&after)==0 && !memcmp(&after,&experiment.time,sizeof(after)));
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0);
    assert(erts_knytos_poll_close(experiment.set)==0);
    static const char text[]="ERTS TIME CORE actual supervisor timer pools worker clocks finite deadlines retained sources and exact join PASS";
    uint32_t truncated=99;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.time",17,text,sizeof(text)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
