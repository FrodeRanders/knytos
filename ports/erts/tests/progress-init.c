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
#include "erl_thr_progress.h"
#include "erl_thr_queue.h"
#include "erts_alloc_bootstrap.h"
#include "erts_poll_native.h"
#include "erts_progress_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 217
#endif

static int armed;
static unsigned progress_allocations, queue_allocations, reports, destroyed;
static uint64_t retained;
static struct erts_knytos_progress_snapshot saved;
static ethr_event ready, go;
static ErtsPollSet *set;
static ErtsSysFdType timer;
static char diagnostic[241];

static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats)==KNYTOS_OK);
    return stats.blocks;
}
static void capture(void)
{
    retained=blocks();
    assert(erts_knytos_progress_snapshot(&saved)==0);
}
void *__real_erts_alloc_permanent_aligned(ErtsAlcType_t,Uint,Uint);
void *__wrap_erts_alloc_permanent_aligned(ErtsAlcType_t,Uint,Uint);
int __real_ethr_mutex_destroy(ethr_mutex *);
int __wrap_ethr_mutex_destroy(ethr_mutex *);
int32_t __real_knytos_console_write(const void *,size_t);
int32_t __wrap_knytos_console_write(const void *,size_t);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);

void *__wrap_erts_alloc_permanent_aligned(ErtsAlcType_t type,Uint size,Uint alignment)
{
    if (armed) {
        if (type==ERTS_ALC_T_THR_PRGR_IDATA) ++progress_allocations;
        if (type==ERTS_ALC_T_PRE_ALLOC_DATA) ++queue_allocations;
        if ((CASE==221 && type==ERTS_ALC_T_THR_PRGR_IDATA)
            || (CASE==222 && type==ERTS_ALC_T_PRE_ALLOC_DATA)) {
            /* Inject the statusless provider's allocation-failure contract.
             * This exercises real allocator-fatal retention, not heap or
             * kernel mapping exhaustion, and accepts no new backing. */
            capture();
            erts_alloc_enomem(type,size);
        }
    }
    return __real_erts_alloc_permanent_aligned(type,size,alignment);
}
int __wrap_ethr_mutex_destroy(ethr_mutex *mutex)
{
    if (armed) ++destroyed;
    return __real_ethr_mutex_destroy(mutex);
}
int32_t __wrap_knytos_console_write(const void *p,size_t size)
{
    if (size>=7 && !memcmp(p,"[erts] ",7)) {
        assert(size<=240);
        memcpy(diagnostic,p,size);diagnostic[size]=0;++reports;
    }
    return __real_knytos_console_write(p,size);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;
    if (observing++ || CASE==217) __real_abort();
    assert(reports==1 && !destroyed && blocks()==retained);
    if (CASE!=219) {
        struct erts_knytos_progress_snapshot current;
        assert(erts_knytos_progress_snapshot(&current)==0 && !memcmp(&current,&saved,sizeof(current)));
        if (set) {
            struct knytos_poll_result result;
            assert(erts_knytos_poll_result(set,timer,&result)==EAGAIN);
        }
    }
    if (CASE==221) assert(saved.phase==1 && !saved.queue_phase && progress_allocations==1 && !queue_allocations);
    else if (CASE==222) assert(saved.phase==2 && saved.queue_phase==1 && progress_allocations==1 && queue_allocations==1);
    else if (CASE==220 || CASE==223) assert(!saved.phase && !saved.queue_phase && !progress_allocations && !queue_allocations);
    else assert(saved.phase==2 && saved.queue_phase==2 && progress_allocations==1 && queue_allocations==1);
    if (CASE==221 || CASE==222) assert(strstr(diagnostic,"[erts] allocation fatal"));
    else assert(strstr(diagnostic,CASE==224 ? "function=register native managed participant" :
                      CASE==225 ? "function=register native unmanaged participant" :
                      CASE==226 ? "function=initialize native thread queue" :
                                  "function=initialize native thread progress"));
    static const char message[]="ERTS PROGRESS INIT terminal rejection retains complete roster queue prefix and original backing PASS\n";
    assert(__real_knytos_console_write(message,sizeof(message)-1)==KNYTOS_OK);
    __real_abort();
}
static void finalizer(void)
{
    static const char message[]="ERTS PROGRESS INIT unexpected finalizer\n";
    __real_knytos_console_write(message,sizeof(message)-1);
}
static void *worker(void *argument)
{
    assert(!argument && !erts_thr_progress_data() && !erts_thr_progress_is_managed_thread());
    if (CASE==219) {
        ethr_event_set(&ready);assert(ethr_event_wait(&go)==0);
        erts_knytos_init_progress();__real_abort();
    }
    ErtsThrPrgrDelayHandle first=erts_thr_progress_unmanaged_delay();
    ErtsThrPrgrDelayHandle second=erts_thr_progress_unmanaged_delay();
    assert(first>=0 && first<=1 && second==first);
    ethr_event_set(&ready);assert(ethr_event_wait(&go)==0);
    erts_thr_progress_unmanaged_continue(second);
    erts_thr_progress_unmanaged_continue(first);
    assert(!erts_thr_progress_data());
    return NULL;
}
int main(void)
{
    assert(!blocks());
    if (CASE!=217) assert(atexit(finalizer)==0);
    erts_knytos_bootstrap_allocators();
    if (CASE==223) {armed=1;capture();erts_knytos_init_progress();__real_abort();}
    erts_knytos_init_check_io();
    set=erts_knytos_check_io_pollset();
    assert(set && erts_knytos_poll_timer(set,5000,&timer)==0);
    armed=1;
    if (CASE==220) {capture();erts_thr_progress_init(INT_MAX,INT_MAX,INT_MAX);__real_abort();}
    erts_knytos_init_progress();
    assert(erts_knytos_progress_ready());
    capture();
    assert(saved.phase==2 && saved.queue_phase==2 && saved.requested_bytes>0);
    assert(saved.managed_slots==4 && saved.unmanaged_slots==2);
    assert(!saved.managed_registered && !saved.unmanaged_registered && saved.unused_callbacks==6);
    assert(saved.empty_wakeup_slots==2*ERTS_THR_PRGR_WAKEUP_DATA_SIZE);
    assert(!saved.unmanaged_refs[0] && !saved.unmanaged_refs[1]);
    assert(progress_allocations==1 && queue_allocations==1);
    if (CASE==218) {erts_knytos_init_progress();__real_abort();}
    if (CASE==224) {erts_thr_progress_register_managed_thread(NULL,NULL,0,0);__real_abort();}
    if (CASE==225) {erts_thr_progress_register_unmanaged_thread(NULL);__real_abort();}
    if (CASE==226) {erts_thr_q_init();__real_abort();}
    armed=0;
    ethr_late_init_data late=ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads=1;late.reader_groups=1;
    assert(ethr_late_init(&late)==0);erts_errno_late_init();
    assert(ethr_event_init(&ready)==0 && ethr_event_init(&go)==0);
    ethr_tid tid;assert(ethr_thr_create(&tid,worker,NULL,NULL)==0);
    assert(ethr_event_wait(&ready)==0);
    if (CASE==219) {capture();armed=1;ethr_event_set(&go);void *result;(void)ethr_thr_join(tid,&result);__real_abort();}
    ErtsThrPrgrDelayHandle held=erts_thr_progress_unmanaged_delay();
    struct erts_knytos_progress_snapshot during;
    assert(erts_knytos_progress_snapshot(&during)==0);
    assert(during.unmanaged_refs[held]==3 && !during.unmanaged_refs[1-held]);
    assert(during.current==saved.current && !during.managed_registered && !during.unmanaged_registered);
    erts_thr_progress_unmanaged_continue(held);
    assert(erts_knytos_progress_snapshot(&during)==0 && during.unmanaged_refs[held]==2);
    ethr_event_set(&go);
    void *result;assert(ethr_thr_join(tid,&result)==0 && !result);
    assert(erts_knytos_progress_snapshot(&during)==0 && !memcmp(&during,&saved,sizeof(during)));
    assert(!erts_thr_progress_data() && !erts_get_scheduler_data());
    assert(!erts_thr_progress_has_reached(erts_thr_progress_later(NULL)));
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0);
    assert(erts_knytos_poll_close(set)==0);
    static const char message[]="ERTS PROGRESS INIT real roster queue allocator nested unmanaged delays exact joins and retained current PASS";
    uint32_t truncated=77;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.progress",21,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
