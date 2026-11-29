/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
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
#include "erl_process.h"
#include "erl_check_io.h"
#define GET_ERL_AF_ALLOC_IMPL
#include "erl_afit_alloc.h"
#include "erts_poll_wake.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 156
#endif

static struct erts_poll_thread wake, empty;
static ethr_event go, publish;
static _Alignas(64) AFAllctr_t instances[3];
static Allctr_t target_before;
static struct knytos_event *wake_before;
static unsigned reports, destroyed_mutexes, freed_carriers, before_destroy, before_free;
static unsigned creates, rejected_closes;
static int armed, reject_close;
static uint64_t expected_blocks;
static char diagnostic[241];
static unsigned payload;

struct knytos_event *__real_knytos_event_create(void);
int32_t __real_knytos_event_destroy(struct knytos_event *);
int32_t __real_knytos_event_set(const struct knytos_event *);
int32_t __real_knytos_event_reset(const struct knytos_event *);
int32_t __real_knytos_event_wait_on(const struct knytos_event *, int64_t);
int __real_ethr_mutex_destroy(ethr_mutex *);
void __real_erts_sys_aligned_free(UWord, void *);
int32_t __real_knytos_console_write(const void *, size_t);
_Noreturn void __real_abort(void);
struct knytos_event *__wrap_knytos_event_create(void);
int32_t __wrap_knytos_event_destroy(struct knytos_event *);
int32_t __wrap_knytos_event_set(const struct knytos_event *);
int32_t __wrap_knytos_event_reset(const struct knytos_event *);
int32_t __wrap_knytos_event_wait_on(const struct knytos_event *, int64_t);
int __wrap_ethr_mutex_destroy(ethr_mutex *);
void __wrap_erts_sys_aligned_free(UWord, void *);
int32_t __wrap_knytos_console_write(const void *, size_t);
_Noreturn void __wrap_abort(void);

static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    return stats.blocks;
}

static uint64_t now_ns(void)
{
    uint64_t value;
    assert(knytos_clock_monotonic_ns(&value) == KNYTOS_OK);
    return value;
}

struct knytos_event *__wrap_knytos_event_create(void)
{
    ++creates;
    if (armed && CASE == 157) return NULL;
    return __real_knytos_event_create();
}

int32_t __wrap_knytos_event_destroy(struct knytos_event *event)
{
    if (event == wake.interrupt.native && reject_close) {
        reject_close = 0; ++rejected_closes;
        return KNYTOS_BUSY;
    }
    return __real_knytos_event_destroy(event);
}

int32_t __wrap_knytos_event_set(const struct knytos_event *event)
{
    if (event == wake.interrupt.native && armed && CASE == 160) return KNYTOS_UNAVAILABLE;
    return __real_knytos_event_set(event);
}

int32_t __wrap_knytos_event_reset(const struct knytos_event *event)
{
    if (event == wake.interrupt.native && armed && CASE == 161) return KNYTOS_UNAVAILABLE;
    return __real_knytos_event_reset(event);
}

int32_t __wrap_knytos_event_wait_on(const struct knytos_event *event, int64_t timeout)
{
    if (event == wake.interrupt.native && armed && CASE == 159) return KNYTOS_WAIT_REJECTED;
    return __real_knytos_event_wait_on(event, timeout);
}

int __wrap_ethr_mutex_destroy(ethr_mutex *mutex)
{
    for (unsigned n = 0; n < 3; ++n) {
        Allctr_t *allctr = &instances[n].allctr;
        if (mutex == &allctr->mutex.mtx) {
            assert(!allctr->stopped && allctr->main_carrier && !allctr->main_carrier->next);
            ++destroyed_mutexes;
        }
    }
    return __real_ethr_mutex_destroy(mutex);
}

void __wrap_erts_sys_aligned_free(UWord alignment, void *pointer)
{
    for (unsigned n = 0; n < 3; ++n) {
        Allctr_t *allctr = &instances[n].allctr;
        if (pointer == allctr->main_carrier) {
            assert(allctr->stopped && !allctr->mutex.mtx.native && !allctr->mbc_list.first);
            ++freed_carriers;
        }
    }
    __real_erts_sys_aligned_free(alignment, pointer);
}

int32_t __wrap_knytos_console_write(const void *bytes, size_t length)
{
    if ((length >= 18 && !memcmp(bytes, "[erts] fatal error", 18)) ||
        (length >= 29 && !memcmp(bytes, "[erts] event operation failed\n", 29))) {
        assert(length <= 240);
        memcpy(diagnostic, bytes, length); diagnostic[length] = 0;
        ++reports;
        if (CASE == 168) return -1;
    }
    return __real_knytos_console_write(bytes, length);
}

static void construct(unsigned n)
{
    AllctrInit_t init = {.name_prefix = "wake_", .alloc_no = ERTS_ALC_A_STANDARD,
        .alloc_strat = ERTS_ALC_S_AFIT, .ts = 1, .cp = -1, .mmbc0 = 1,
        .sbct = 512*1024, .rsbcst = 20, .rsbcmt = 80, .rmbcmt = 50,
        .mmbcs = 64*1024, .smbcs = 64*1024, .lmbcs = 64*1024,
        .mbcgs = 10, .acnl = 1000};
    AFAllctrInit_t strategy = ERTS_DEFAULT_AF_ALLCTR_INIT;
    uint64_t before = blocks();
    assert(erts_afalc_start(&instances[n], &strategy, &init) == &instances[n].allctr);
    assert(blocks() == before+2);
}

static void stopped(unsigned n)
{
    Allctr_t *allctr = &instances[n].allctr;
    assert(allctr->stopped && !allctr->main_carrier && !allctr->mbc_list.first && !allctr->mbc_list.last);
    assert(!allctr->sbc_list.first && !allctr->mutex.mtx.native);
}

static void stop(unsigned n)
{
    uint64_t before = blocks();
    erts_alcu_stop(&instances[n].allctr);
    assert(blocks() == before-2);
    stopped(n);
}

_Noreturn void __wrap_abort(void)
{
    if (CASE == 156 || CASE == 157) __real_abort();
    assert(reports == 1 && wake.interrupt.native == wake_before && blocks() == expected_blocks);
    assert(instances[0].allctr.main_carrier && !instances[0].allctr.stopped);
    assert(!memcmp(&instances[1].allctr, &target_before, sizeof(target_before)));
    assert(destroyed_mutexes == before_destroy + ((CASE == 162 || CASE == 168) ? 1u : 0u));
    assert(freed_carriers == before_free);
    const char *operation = CASE == 158 ? "function=set poll interrupt error=22" :
        CASE <= 161 ? "event operation failed" :
        (CASE == 162 || CASE == 168) ? "function=destroy mutex error=16" :
        CASE == 163 ? "function=verify unused allocator error=16" :
                      "function=stop local allocator error=22";
    assert(strstr(diagnostic, operation));
    assert(__real_knytos_event_wait_on(wake_before, 0) == (CASE == 161 ? KNYTOS_OK : KNYTOS_DEADLINE));
    static const char marker[] = "ERTS POLL WAKE terminal failure retains wake carrier mutex and input PASS\n";
    assert(__real_knytos_console_write(marker, sizeof(marker)-1) == KNYTOS_OK);
    __real_abort();
}

static void finalizer(void)
{
    static const char marker[] = "ERTS POLL WAKE unexpected finalizer\n";
    __real_knytos_console_write(marker, sizeof(marker)-1);
}

static void capture(void)
{
    memcpy(&target_before, &instances[1].allctr, sizeof(target_before));
    expected_blocks = blocks();
    before_destroy = destroyed_mutexes; before_free = freed_carriers;
    wake_before = wake.interrupt.native;
}

static void poke(void)
{
    /* Caller-owned argument record, not an initialized/registered scheduler.
     * The actual common helper consumes only psi for this poll-sleep flag. */
    ErtsSchedulerSleepInfo sleep = {0};
    sleep.psi = &wake;
    erts_sched_finish_poke(&sleep, ERTS_SSI_FLG_POLL_SLEEPING);
}

static void pause_ns(uint64_t duration)
{
    /* Fixture-only, bounded timing for unrelated-wake injection. This does
     * not establish waiter registration or serve as resource readiness. */
    uint64_t end = now_ns()+duration, now;
    while ((now = now_ns()) < end) {
        int status = knytos_thread_wait((uint32_t)((end-now+999999)/1000000));
        assert(status == KNYTOS_OK || status == KNYTOS_DEADLINE);
    }
}

static void *worker(void *argument)
{
    if (CASE == 159) {
        capture(); armed = 1;
        erts_knytos_poll_wake_wait(&wake, -1);
        abort();
    }
    assert(ethr_event_wait(&go) == 0);
    for (unsigned n = 0; n < 8; ++n) {
        assert(knytos_thread_signal(0) == KNYTOS_OK);
        pause_ns(30000000);
    }
    assert(ethr_event_wait(&publish) == 0);
    construct(2); stop(2);
    payload = 42;
    poke();
    return argument;
}

int main(void)
{
    assert(blocks() == 0);
    if (CASE >= 158) assert(atexit(finalizer) == 0);
    erts_thr_init_data_t early = ERTS_THR_INIT_DATA_DEF_INITER;
    erts_thr_init(&early);
    AlcUInit_t utility = ERTS_DEFAULT_ALCU_INIT;
    utility.ycs = 4096; erts_alcu_init(&utility); erts_afalc_init();
    construct(0); construct(1);
    assert(erts_knytos_poll_wake_init(NULL) == EINVAL);
    assert(erts_knytos_poll_wake_init(&wake) == 0 && blocks() == 6);
    wake_before = wake.interrupt.native;
    assert(erts_knytos_poll_wake_init(&wake) == EINVAL && wake.interrupt.native == wake_before);
    assert(erts_knytos_poll_wake_close(&empty) == EINVAL);
    assert(erts_knytos_poll_wake_wait(&empty, 0) == EINVAL);
    assert(erts_knytos_poll_wake_wait(&wake, -2) == EINVAL);
    erts_check_io_interrupt(NULL, 0); erts_check_io_interrupt(NULL, 1);
    assert(erts_knytos_poll_wake_wait(&wake, 0) == ETIMEDOUT);
    if (CASE == 157) {
        unsigned before = creates;
        armed = 1;
        assert(erts_knytos_poll_wake_init(&empty) == ENOMEM && !empty.interrupt.native);
        assert(creates == before+1 && blocks() == 6 && wake.interrupt.native == wake_before);
        armed = 0;
    }
    if (CASE >= 158 && CASE != 159) {
        if (CASE == 161) poke();
        if (CASE == 162 || CASE == 168) erts_mtx_lock(&instances[1].allctr.mutex);
        if (CASE == 163) instances[1].allctr.mbcs.blocks[0].curr.no = 1; /* injected counter */
        if (CASE == 164) stop(1);
        if (CASE == 165) instances[1].allctr.cpool.util_limit = 1; /* injected pool marker */
        if (CASE == 166) instances[1].allctr.dd.use = 1; /* injected deferred marker */
        if (CASE == 167) instances[1].allctr.sys_dealloc = NULL; /* invalid backend marker */
        capture(); armed = 1;
        if (CASE == 158) erts_check_io_interrupt(&wake, 2);
        if (CASE == 160) poke();
        if (CASE == 161) erts_check_io_interrupt(&wake, 0);
        erts_alcu_stop(&instances[1].allctr);
        abort();
    }
    if (CASE == 156 || CASE == 157) {
        reject_close = 1;
        assert(erts_knytos_poll_wake_close(&wake) == EBUSY && rejected_closes == 1);
        assert(wake.interrupt.native == wake_before && blocks() == 6);
        poke();
        assert(erts_knytos_poll_wake_wait(&wake, 0) == 0 && erts_knytos_poll_wake_wait(&wake, 0) == 0);
        erts_check_io_interrupt(&wake, 0);
        uint64_t start = now_ns();
        assert(erts_knytos_poll_wake_wait(&wake, 1) == ETIMEDOUT && now_ns()-start >= 1000000);
    }
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads = 1; late.reader_groups = 1;
    assert(ethr_late_init(&late) == 0);
    assert(ethr_event_init(&go) == 0 && ethr_event_init(&publish) == 0);
    ethr_tid tid;
    assert(ethr_thr_create(&tid, worker, &wake, NULL) == 0);
    if (CASE == 159) {
        /* Main only joins: the injected wait rejection is reached on the
         * accepted worker, while its argument and the wake remain borrowed. */
        ethr_thr_join(tid, NULL);
        abort();
    }
    ethr_event_set(&go);
    uint64_t start = now_ns();
    assert(erts_knytos_poll_wake_wait(&wake, 100000000) == ETIMEDOUT);
    uint64_t elapsed = now_ns()-start;
    assert(elapsed >= 100000000 && elapsed < 220000000);
    ethr_event_set(&publish);
    assert(erts_knytos_poll_wake_wait(&wake, -1) == 0 && payload == 42);
    void *result = NULL;
    assert(ethr_thr_join(tid, &result) == 0 && result == &wake);
    assert(ethr_event_destroy(&go) == 0 && ethr_event_destroy(&publish) == 0);
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    stopped(2); stop(1); stop(0);
    assert(destroyed_mutexes == 3 && freed_carriers == 3);
    assert(erts_knytos_poll_wake_close(&wake) == 0 && !wake.interrupt.native);
    assert(erts_knytos_poll_wake_close(&wake) == EINVAL && blocks() == 1);
    puts(CASE == 157 ? "ERTS POLL WAKE preparation and busy close preserve owner PASS" :
        "ERTS POLL WAKE registered event deadlines common poke exact join and local stop PASS");
    return 0;
}
