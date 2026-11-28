/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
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
#include "erl_alloc.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 118
#endif

/* Borrow the common initializer's mutex only for this fixture. Its containing
 * common runtime retains ownership; the fixture never adopts/destroys it. */
static ethr_mutex *observed_mutex;
static unsigned mutex_calls, create_calls, diagnostics;
static char diagnostic[241];
static ethr_event started;
static AlcUInit_t input, original_input;
int __real_ethr_mutex_init(ethr_mutex *);
struct knytos_mutex *__real_knytos_mutex_create(void);
int32_t __real_knytos_console_write(const void *, size_t);
_Noreturn void __real_abort(void);
int __wrap_ethr_mutex_init(ethr_mutex *);
struct knytos_mutex *__wrap_knytos_mutex_create(void);
int32_t __wrap_knytos_console_write(const void *, size_t);
_Noreturn void __wrap_abort(void);

int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    ++mutex_calls;
    observed_mutex = mutex;
    return __real_ethr_mutex_init(mutex);
}

struct knytos_mutex *__wrap_knytos_mutex_create(void)
{
    ++create_calls;
    return CASE == 123 ? NULL : __real_knytos_mutex_create();
}

int32_t __wrap_knytos_console_write(const void *bytes, size_t length)
{
    static const char prefix[] = "[erts] fatal error";
    if (length >= sizeof(prefix)-1 && !memcmp(bytes, prefix, sizeof(prefix)-1)) {
        assert(length <= 240 && ((const char *)bytes)[length-1] == '\n');
        memcpy(diagnostic, bytes, length); diagnostic[length] = 0;
        ++diagnostics;
        if (CASE == 124) return -1;
    }
    return __real_knytos_console_write(bytes, length);
}

static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    return stats.blocks;
}

_Noreturn void __wrap_abort(void)
{
    assert(CASE >= 119 && CASE <= 124 && diagnostics == 1);
    assert(!memcmp(&input, &original_input, sizeof(input)));
    assert(mutex_calls == ((CASE == 119 || CASE == 120 || CASE == 123) ? 1u : 0u));
    assert(create_calls == mutex_calls);
    assert(strstr(diagnostic, CASE == 123 ? "function=initialize mutex error=12" :
                                           "function=initialize allocator utility error=22"));
    if (CASE != 120) assert(blocks() == (CASE == 119 ? 1u : 0u));
    puts("ERTS ALCU rejected startup preserves input and exact mutex preparation count PASS");
    __real_abort();
}

static void *worker(void *argument)
{
    if (CASE == 120) erts_alcu_init(&input);
    ethr_event_set(&started);
    ethr_mutex_lock(observed_mutex);
    *(unsigned *)argument = 42;
    ethr_mutex_unlock(observed_mutex);
    return argument;
}

int main(void)
{
    erts_thr_init_data_t early = ERTS_THR_INIT_DATA_DEF_INITER;
    erts_thr_init(&early);
    assert(blocks() == 0 && mutex_calls == 0);
    input = (AlcUInit_t){.ycs = (CASE == 121 || CASE == 124) ? ~(UWord)0 :
                              CASE == 125 ? (~(UWord)0)-4095 : 4097, .sac = 1};
    memcpy(&original_input, &input, sizeof(input));
    erts_alcu_init(CASE == 122 ? NULL : &input);
    assert(!memcmp(&input, &original_input, sizeof(input)));
    assert(mutex_calls == 1 && create_calls == 1 && observed_mutex && blocks() == 1);
    if (CASE == 119) erts_alcu_init(&input);
    if (CASE == 125) {
        puts("ERTS ALCU maximum representable carrier input retains one mutex PASS");
        return 0;
    }
    assert(CASE == 118 || CASE == 120);
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads = 1; late.reader_groups = 1;
    assert(ethr_late_init(&late) == 0);
    assert(ethr_event_init(&started) == 0);
    ethr_mutex_lock(observed_mutex);
    ethr_tid tid;
    unsigned value = 0;
    assert(ethr_thr_create(&tid, worker, &value, NULL) == 0);
    assert(ethr_event_wait(&started) == 0);
    ethr_mutex_unlock(observed_mutex);
    void *result = NULL;
    assert(ethr_thr_join(tid, &result) == 0 && result == &value && value == 42);
    assert(ethr_event_destroy(&started) == 0);
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    assert(ethr_mutex_trylock(observed_mutex) == 0);
    ethr_mutex_unlock(observed_mutex);
    assert(blocks() == 1 && mutex_calls == 1 && create_calls == 1);
    puts("ERTS ALCU common bootstrap borrowed mutex worker handoff exact join and retained owner PASS");
    return 0;
}
