/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <limits.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "knytos.h"
#include "erl_misc_utils.h"

#ifndef CASE
#define CASE 109
#endif

static atomic_uint reads, waits, wake_hints, diagnostics;
static atomic_bool stop;
static struct knytos_event *started;

int32_t __real_knytos_clock_monotonic_ns(uint64_t *);
int32_t __real_knytos_thread_wait(uint32_t);
int32_t __real_knytos_console_write(const void *, size_t);
_Noreturn void __real_abort(void);
int32_t __wrap_knytos_clock_monotonic_ns(uint64_t *);
int32_t __wrap_knytos_thread_wait(uint32_t);
int32_t __wrap_knytos_console_write(const void *, size_t);
_Noreturn void __wrap_abort(void);

int32_t __wrap_knytos_clock_monotonic_ns(uint64_t *value)
{
    atomic_fetch_add(&reads, 1);
    return CASE == 113 ? KNYTOS_UNAVAILABLE : __real_knytos_clock_monotonic_ns(value);
}

int32_t __wrap_knytos_thread_wait(uint32_t ms)
{
    atomic_fetch_add(&waits, 1);
    assert(ms > 0);
    if (CASE == 111 || CASE == 115) return KNYTOS_WAIT_REJECTED;
    if (CASE == 114) return KNYTOS_SHUTDOWN;
    int status = __real_knytos_thread_wait(ms);
    if (status == KNYTOS_OK && knytos_thread_is_startup()) atomic_fetch_add(&wake_hints, 1);
    return status;
}

int32_t __wrap_knytos_console_write(const void *bytes, size_t length)
{
    static const char message[] = "[erts] native sleep failed\n";
    if (length == sizeof(message)-1 && !memcmp(bytes, message, length)) {
        atomic_fetch_add(&diagnostics, 1);
        if (CASE == 115) return -1;
    }
    return __real_knytos_console_write(bytes, length);
}

_Noreturn void __wrap_abort(void)
{
    assert(CASE >= 111 && atomic_load(&diagnostics) == 1 && atomic_load(&reads) == 1);
    assert(atomic_load(&waits) == ((CASE == 112 || CASE == 113) ? 0u : 1u));
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK && stats.blocks == 0);
    puts("ERTS SLEEP terminal no replay and zero owners PASS");
    __real_abort();
}

static uint64_t now_ns(void)
{
    uint64_t now;
    assert(knytos_clock_monotonic_ns(&now) == KNYTOS_OK);
    return now;
}

static void worker(void *argument)
{
    assert(argument == &stop);
    assert(knytos_event_set(started) == KNYTOS_OK);
    for (unsigned i = 0; !atomic_load(&stop); ++i) {
        assert(i < 10000);
        assert(knytos_thread_signal(0) == KNYTOS_OK);
        uint64_t before = now_ns();
        assert(erts_milli_sleep(1) == 0 && now_ns() - before >= 1000000);
    }
}

int main(void)
{
    assert(erts_milli_sleep(0) == 0 && erts_milli_sleep(LONG_MIN) == 0);
    assert(atomic_load(&reads) == 0 && atomic_load(&waits) == 0);
    if (CASE >= 111) {
        (void)erts_milli_sleep(CASE == 112 ? LONG_MAX : 1);
        return 1;
    }
    started = knytos_event_create();
    assert(started && knytos_thread_start(1, 1, worker, &stop) == KNYTOS_OK);
    assert(knytos_event_wait_on(started, 5000) == KNYTOS_OK);
    uint64_t before = now_ns();
    assert(erts_milli_sleep(30) == 0 && now_ns() - before >= 30000000);
    atomic_store(&stop, true);
    assert(knytos_thread_join(1) == KNYTOS_OK);
    assert(knytos_event_destroy(started) == KNYTOS_OK);
    assert(atomic_load(&wake_hints) > 0);
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK && stats.blocks == 0);
    puts("ERTS SLEEP common startup worker unrelated wakes exact deadline and zero owners PASS");
    return 0;
}
