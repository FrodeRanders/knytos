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
#include "erl_driver.h"
#include "erts_alloc_bootstrap.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 198
#endif
#define UNKNOWN_COUNT 96

struct lookup_work {
    ethr_event gate;
    char *results[UNKNOWN_COUNT];
};
static struct lookup_work work[2];
static char *cached, *uncached;
static uint64_t retained_blocks;
static unsigned reports, lock_creations, lock_destructions, saved_creations;
static int arming;
/* Test-only borrows of the common runtime's lock and tables. Never adopted. */
static ethr_rwmutex *lookup_lock;
static ethr_rwmutex saved_lock;
static ErtsAllocatorFunctions_t saved_functions[ERTS_ALC_A_MAX+1];
static ErtsAllocatorInfo_t saved_info[ERTS_ALC_A_MAX+1];
static char diagnostic[241];

int __real_ethr_rwmutex_init_opt(ethr_rwmutex *, ethr_rwmutex_opt *);
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *, ethr_rwmutex_opt *);
int __real_ethr_rwmutex_destroy(ethr_rwmutex *);
int __wrap_ethr_rwmutex_destroy(ethr_rwmutex *);
int32_t __real_knytos_console_write(const void *, size_t);
int32_t __wrap_knytos_console_write(const void *, size_t);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);

static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    return stats.blocks;
}
static void capture(void)
{
    retained_blocks = blocks(); saved_creations = lock_creations;
    memcpy(saved_functions, erts_allctrs, sizeof(saved_functions));
    memcpy(saved_info, erts_allctrs_info, sizeof(saved_info));
    if (lookup_lock) saved_lock = *lookup_lock;
}
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *lock, ethr_rwmutex_opt *options)
{
    if (arming) {
        lookup_lock = lock;
        if (CASE == 201) { capture(); return ENOMEM; }
    }
    int status = __real_ethr_rwmutex_init_opt(lock, options);
    if (arming && !status) ++lock_creations;
    return status;
}
int __wrap_ethr_rwmutex_destroy(ethr_rwmutex *lock)
{
    if (lock == lookup_lock) ++lock_destructions;
    return __real_ethr_rwmutex_destroy(lock);
}
int32_t __wrap_knytos_console_write(const void *bytes, size_t length)
{
    if (length >= 7 && !memcmp(bytes, "[erts] ", 7)) {
        assert(length <= 240); memcpy(diagnostic, bytes, length);
        diagnostic[length] = 0; ++reports;
    }
    return __real_knytos_console_write(bytes, length);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;
    if (observing++ || CASE == 198) __real_abort();
    assert(reports == 1 && blocks() == retained_blocks && lock_creations == saved_creations);
    assert(!lock_destructions && cached && !strcmp(cached, "einval"));
    assert(uncached && !strcmp(uncached, "errno_-2147483648"));
    assert(!memcmp(saved_functions, erts_allctrs, sizeof(saved_functions)));
    assert(!memcmp(saved_info, erts_allctrs_info, sizeof(saved_info)));
    if (lookup_lock) assert(!memcmp(&saved_lock, lookup_lock, sizeof(saved_lock)));
    const char *expected = CASE == 199 ? "function=lookup errno before lock publication error=22" :
                           CASE == 200 ? "function=initialize errno lookup lock error=22" :
                                         "function=initialize rwmutex error=12";
    assert(strstr(diagnostic, expected));
    static const char marker[] = "ERTS ERRNO rejected lookup or lock preparation retains complete cache tables and backing PASS\n";
    assert(__real_knytos_console_write(marker, sizeof(marker)-1) == KNYTOS_OK);
    __real_abort();
}
static void finalizer(void)
{
    static const char marker[] = "ERTS ERRNO unexpected finalizer\n";
    __real_knytos_console_write(marker, sizeof(marker)-1);
}
static void unknown(int number, const char *actual)
{
    char expected[40];
    assert(snprintf(expected, sizeof(expected), "errno_%d", number) > 0);
    if (strcmp(actual, expected))
        fprintf(stderr, "ERTS ERRNO mismatch number=%d actual=%s expected=%s\n", number, actual, expected);
    assert(!strcmp(actual, expected));
}
static void vectors(void)
{
    static const struct { int number; const char *name; } cases[] = {
        {EINVAL,"einval"}, {ENOMEM,"enomem"}, {EBUSY,"ebusy"}, {EAGAIN,"eagain"},
        {ENOENT,"enoent"}, {ENOSPC,"enospc"}, {ETIMEDOUT,"etimedout"}
    };
    for (unsigned n = 0; n < sizeof(cases)/sizeof(cases[0]); ++n)
        assert(!strcmp(erl_errno_id(cases[n].number), cases[n].name));
    unknown(0, erl_errno_id(0)); unknown(INT_MIN, erl_errno_id(INT_MIN));
    unknown(INT_MAX, erl_errno_id(INT_MAX)); unknown(-1, erl_errno_id(-1));
    if (EWOULDBLOCK == EAGAIN) assert(erl_errno_id(EWOULDBLOCK) == erl_errno_id(EAGAIN));
}
static void *worker(void *argument)
{
    if (CASE == 199) { capture(); (void)erl_errno_id(EINVAL); __real_abort(); }
    struct lookup_work *item = argument;
    assert(ethr_event_wait(&item->gate) == 0);
    for (unsigned round = 0; round < 4; ++round) {
        vectors();
        for (int n = 0; n < UNKNOWN_COUNT; ++n) {
            char *p = erl_errno_id(65536+n); unknown(65536+n, p);
            if (round) assert(item->results[n] == p);
            item->results[n] = p;
        }
    }
    return argument;
}
int main(void)
{
    assert(blocks() == 0);
    if (CASE != 198) assert(atexit(finalizer) == 0);
    /* The real common prefix initializes the cache after the global allocator.
     * No early malloc fallback or replacement error-name table is installed. */
    erts_knytos_bootstrap_allocators();
    cached = erl_errno_id(EINVAL); uncached = erl_errno_id(INT_MIN);
    vectors();
    uint64_t before = blocks();
    for (unsigned n = 0; n < 64; ++n) vectors();
    assert(blocks() == before && cached == erl_errno_id(EINVAL) && uncached == erl_errno_id(INT_MIN));
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads = 1; late.reader_groups = 1;
    assert(ethr_late_init(&late) == 0);
    if (CASE != 199) {
        arming = 1; erts_errno_late_init(); arming = 0;
        assert(lookup_lock && lookup_lock->native && lock_creations == 1);
        if (CASE == 200) { capture(); erts_errno_late_init(); __real_abort(); }
    }
    ethr_tid tids[2];
    for (unsigned n = 0; n < 2; ++n) {
        assert(ethr_event_init(&work[n].gate) == 0);
        assert(ethr_thr_create(&tids[n], worker, &work[n], NULL) == 0);
        if (CASE == 199) { void *result = NULL; (void)ethr_thr_join(tids[n], &result); __real_abort(); }
    }
    for (unsigned n = 0; n < 2; ++n) ethr_event_set(&work[n].gate);
    for (unsigned n = 0; n < 2; ++n) {
        void *result = NULL;
        assert(ethr_thr_join(tids[n], &result) == 0 && result == &work[n]);
        ethr_event_destroy(&work[n].gate);
    }
    for (int n = 0; n < UNKNOWN_COUNT; ++n) {
        assert(work[0].results[n] == work[1].results[n]);
        assert(work[0].results[n] == erl_errno_id(65536+n));
        unknown(65536+n, work[0].results[n]);
    }
    vectors();
    assert(cached == erl_errno_id(EINVAL) && uncached == erl_errno_id(INT_MIN));
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    assert(lookup_lock->native && lock_creations == 1 && !lock_destructions);
    puts("ERTS ERRNO real cache full-width names concurrent hash growth stable pointers exact joins PASS");
    return 0;
}
