/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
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
#define GET_ERL_ALLOC_UTIL_IMPL
#include "erl_alloc_util.h"
#include "erl_thr_progress.h"
#include "erts_alloc_bootstrap.h"
#include "erts_poll_native.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 237
#endif
enum { WORKERS = KNYTOS_THREAD_SLOT_LIMIT };
_Static_assert(WORKERS == 7 && KNYTOS_ETHR_MAIN_THREAD_LIMIT == 8, "eight participant profile");
static ethr_mutex mutex;
static ethr_cond condition;
static ethr_event ready, go;
static ethr_tsd_key key;
static unsigned waiting, phase, completed;
static int armed, submission_failed, join_rejected;
static uint64_t before_worker_std;
static struct input {
    unsigned index, round, cleaned;
    ethr_tid tid;
    ethr_ts_event *borrowed;
    unsigned char payload[128];
} inputs[WORKERS];

static uint64_t standard_bytes(void)
{
    ErtsAllocatorInfo_t *info = &erts_allctrs_info[ERTS_ALC_T2A(ERTS_ALC_T_ETHR_STD)];
    assert(info->enabled && info->alloc_util && !info->thr_spec && info->extra);
    AllctrSize_t size;
    erts_alcu_current_size(info->extra, &size, NULL, 0);
    return size.blocks;
}
int32_t __real_knytos_thread_start(uint32_t, uint32_t, knytos_thread_entry, void *);
int32_t __wrap_knytos_thread_start(uint32_t, uint32_t, knytos_thread_entry, void *);
int32_t __real_knytos_thread_join(uint32_t);
int32_t __wrap_knytos_thread_join(uint32_t);
struct knytos_event *__real_knytos_event_create(void);
struct knytos_event *__wrap_knytos_event_create(void);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);

int32_t __wrap_knytos_thread_start(uint32_t slot, uint32_t lp, knytos_thread_entry entry, void *arg)
{
    if (armed && CASE == 238 && slot == WORKERS && !submission_failed) {
        /* Real kernel submission rejection, before a worker is accepted. */
        int status = __real_knytos_thread_start(slot, UINT32_MAX, entry, arg);
        assert(status == KNYTOS_UNAVAILABLE);
        submission_failed = 1;
        return status;
    }
    return __real_knytos_thread_start(slot, lp, entry, arg);
}
int32_t __wrap_knytos_thread_join(uint32_t slot)
{
    if (armed && CASE == 239 && slot == WORKERS && !join_rejected) {
        /* Inject observation rejection at the C boundary; no native join or
         * release occurs. This qualifies the enclosing ethread owner only. */
        join_rejected = 1;
        return KNYTOS_WAIT_REJECTED;
    }
    return __real_knytos_thread_join(slot);
}
struct knytos_event *__wrap_knytos_event_create(void)
{
    if (armed && CASE == 240 && !knytos_thread_is_startup() && ethr_self().slot == WORKERS)
        return NULL;
    return __real_knytos_event_create();
}
_Noreturn void __wrap_abort(void)
{
    static int observing;
    if (observing++ || CASE != 240) __real_abort();
    assert(!knytos_thread_is_startup() && ethr_self().slot == WORKERS);
    assert(erts_knytos_late_startup_ready() && ethr_no_used_tse() == WORKERS);
    assert(standard_bytes() == before_worker_std);
    for (unsigned i = 0; i < WORKERS; ++i)
        assert(!inputs[i].cleaned && inputs[i].payload[0] == 0x41 + i);
    static const char message[] = "ERTS WORKER CAPACITY accepted high-slot failure retains complete cohort PASS\n";
    assert(knytos_console_write(message, sizeof(message)-1) == KNYTOS_OK);
    __real_abort();
}
static void finalizer(void)
{
    static const char message[] = "ERTS WORKER CAPACITY unexpected finalizer\n";
    knytos_console_write(message, sizeof(message)-1);
}
static void cleanup(void *arg)
{
    struct input *input = arg;
    assert(ethr_equal_tids(ethr_self(), input->tid) && !ethr_tsd_get(key));
    ++input->cleaned;
}
static void *worker(void *arg)
{
    struct input *input = arg;
    assert(!errno && !ethr_tsd_get(key) && knytos_thread_slot_capacity() == WORKERS);
    assert(ethr_tsd_set(key, input) == 0);
    errno = 100 + input->index;
    ethr_ts_event *event = ethr_get_ts_event();
    assert(event && (event->iflgs & ETHR_TS_EV_BUSY));
    input->borrowed = event;
    if (!input->round) {
        ethr_mutex_lock(&mutex);
        if (++waiting == WORKERS) ethr_event_set(&ready);
        while (!phase) assert(ethr_cond_wait(&condition, &mutex) == 0);
        ++completed;
        ethr_mutex_unlock(&mutex);
    } else ethr_event_set(&ready);
    /* Main retains this borrowed TSE until its producer call returns. A
     * separate main-owned gate ends the borrow before thread exit/cleanup. */
    if (input->index == WORKERS-1) {
        assert(ethr_event_wait(&event->event) == 0);
        assert(ethr_event_wait(&go) == 0);
    }
    assert(errno == (int)(100 + input->index) && ethr_tsd_get(key) == input);
    for (unsigned n = 0; n < sizeof(input->payload); ++n)
        assert(input->payload[n] == 0x41 + input->index);
    ethr_leave_ts_event(event);
    return input;
}
int main(void)
{
    assert(knytos_thread_slot_capacity() == WORKERS);
    if (CASE == 240) assert(atexit(finalizer) == 0);
    erts_knytos_bootstrap_allocators();
    erts_knytos_init_check_io();
    erts_knytos_init_progress();
    erts_knytos_late_startup();
    uint64_t before = standard_bytes();
    assert(knytos_tsd_key_create_with_destructor(&key, cleanup) == KNYTOS_OK);
    assert(ethr_mutex_init(&mutex) == 0 && ethr_cond_init(&condition) == 0);
    assert(ethr_event_init(&ready) == 0 && ethr_event_init(&go) == 0);
    errno = 79;
    armed = 1;
    for (unsigned i = 0; i < WORKERS; ++i) {
        inputs[i].index = i;
        memset(inputs[i].payload, 0x41+i, sizeof(inputs[i].payload));
        if (i == WORKERS-1) before_worker_std = standard_bytes();
        if (CASE == 238 && i == WORKERS-1) {
            ethr_tid untouched = {99, 99};
            assert(ethr_thr_create(&untouched, worker, &inputs[i], NULL) == EAGAIN);
            assert(untouched.slot == 99 && untouched.generation == 99 && submission_failed);
            assert(standard_bytes() == before_worker_std && ethr_no_used_tse() == WORKERS);
        }
        assert(ethr_thr_create(&inputs[i].tid, worker, &inputs[i], NULL) == 0);
        assert(inputs[i].tid.slot == i+1 && inputs[i].tid.generation);
    }
    assert(ethr_event_wait(&ready) == 0);
    ethr_mutex_lock(&mutex);
    assert(waiting == WORKERS && !completed && errno == 79);
    assert(ethr_no_used_tse() == WORKERS+1 && !ethr_tsd_get(key));
    assert(ethr_cond_destroy(&condition) == EBUSY);
    ethr_tid untouched = {99, 99};
    assert(ethr_thr_create(&untouched, worker, NULL, NULL) == EAGAIN);
    assert(untouched.slot == 99 && untouched.generation == 99);
    phase = 1;
    ethr_cond_broadcast(&condition);
    ethr_mutex_unlock(&mutex);
    struct input *last = &inputs[WORKERS-1];
    ethr_event_set(&last->borrowed->event);
    ethr_event_set(&go);
    if (CASE == 239) {
        void *result = &key;
        assert(ethr_thr_join(last->tid, &result) == EAGAIN && result == &key && join_rejected);
        assert(ethr_thr_create(&untouched, worker, NULL, NULL) == EAGAIN);
        char name[ETHR_THR_NAME_MAX+1];
        assert(ethr_getname(last->tid, name, sizeof(name)) == 0);
    }
    void *result = NULL;
    assert(ethr_thr_join(last->tid, &result) == 0 && result == last && last->cleaned == 1);
    ethr_tid retired = last->tid;
    last->round = 1;
    ethr_event_reset(&ready);
    ethr_event_reset(&go);
    assert(ethr_thr_create(&last->tid, worker, last, NULL) == 0);
    assert(last->tid.slot == WORKERS && !ethr_equal_tids(last->tid, retired));
    result = &key;
    assert(ethr_thr_join(retired, &result) == EINVAL && result == &key);
    assert(ethr_event_wait(&ready) == 0);
    ethr_event_set(&last->borrowed->event);
    ethr_event_set(&go);
    for (unsigned i = 0; i < WORKERS; ++i) {
        assert(ethr_thr_join(inputs[i].tid, &result) == 0 && result == &inputs[i]);
        assert(inputs[i].cleaned == (i == WORKERS-1 ? 2u : 1u));
    }
    assert(completed == WORKERS && errno == 79 && ethr_no_used_tse() == 1);
    assert(standard_bytes() == before);
    assert(ethr_tsd_key_delete(key) == 0 && knytos_ethr_threads_shutdown() == 0);
    assert(ethr_cond_destroy(&condition) == 0 && ethr_mutex_destroy(&mutex) == 0);
    assert(ethr_event_destroy(&ready) == 0 && ethr_event_destroy(&go) == 0);
    assert(knytos_ethr_ts_events_clear() == 0 && !ethr_no_used_tse());
    assert(erts_knytos_poll_close(erts_knytos_check_io_pollset()) == 0);
    assert(!erts_thr_progress_data() && !erts_get_scheduler_data());
    static const char message[] = "ERTS WORKER CAPACITY eight participants broadcast high-slot events errno TSD exact joins and reuse PASS";
    uint32_t truncated = 77;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO, "erts.startup.workers", 20,
        message, sizeof(message)-1, &truncated) == KNYTOS_OK && !truncated);
    return 0;
}
