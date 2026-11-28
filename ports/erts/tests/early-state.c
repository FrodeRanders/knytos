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
#include "erl_thr_progress.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 136
#endif

static unsigned progress_attempts, process_attempts, diagnostics;
/* Test-only borrows of the common runtime's TSD registrations. Never delete
 * them or turn their scalar identities into capability/resource owners. */
static ethr_tsd_key progress_key, process_key;
static ErtsThrPrgrVal initial;
static uint64_t expected_blocks;
static char diagnostic[241];

int __real_ethr_tsd_key_create(ethr_tsd_key *, char *);
int __wrap_ethr_tsd_key_create(ethr_tsd_key *, char *);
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

int __wrap_ethr_tsd_key_create(ethr_tsd_key *key, char *name)
{
    int progress = name && !strcmp(name, "erts_thr_prgr_data_key");
    int process = name && !strcmp(name, "erts_sched_data_key");
    if (progress) ++progress_attempts;
    if (process) ++process_attempts;
    if ((progress && CASE == 141) || (process && CASE == 142)) return EAGAIN;
    int status = __real_ethr_tsd_key_create(key, name);
    if (!status && progress) progress_key = *key;
    if (!status && process) process_key = *key;
    return status;
}

int32_t __wrap_knytos_console_write(const void *bytes, size_t length)
{
    static const char prefix[] = "[erts] fatal error";
    if (length >= sizeof(prefix)-1 && !memcmp(bytes, prefix, sizeof(prefix)-1)) {
        assert(length <= 240 && ((const char *)bytes)[length-1] == '\n');
        memcpy(diagnostic, bytes, length); diagnostic[length] = 0;
        ++diagnostics;
        if (CASE == 143) return KNYTOS_UNAVAILABLE;
    }
    return __real_knytos_console_write(bytes, length);
}

static void observe(void)
{
    assert(erts_thr_prgr_data_key__ == progress_key && progress_key != process_key);
    assert(!erts_thr_progress_data() && !erts_thr_progress_is_managed_thread());
    assert(!erts_get_scheduler_data());
    ErtsThrPrgrVal current = erts_thr_progress_current();
    ErtsThrPrgrVal later = erts_thr_progress_later(NULL);
    assert(erts_thr_progress_equal(current, initial));
    assert(erts_thr_progress_has_reached(current) && !erts_thr_progress_has_reached(later));
    assert(erts_thr_progress_cmp(later, current) > 0 && erts_thr_progress_cmp(current, later) < 0);
    assert(erts_thr_progress_cmp(current, current) == 0);
    assert(erts_thr_progress_equal(erts_thr_progress_current_to_later__(current), later));
    /* No managed participant is registered and no progress value is advanced.
     * A future value here grants no quiescence or reclamation authority. */
}

_Noreturn void __wrap_abort(void)
{
    assert(CASE != 136 && diagnostics == 1 && progress_attempts == 1);
    assert(process_attempts == (CASE == 141 ? 0u : 1u));
    assert(blocks() == expected_blocks);
    if (CASE == 141) {
        assert(!progress_key && !process_key && erts_thr_prgr_data_key__ == 0);
    } else if (CASE == 142) {
        assert(progress_key && !process_key && erts_thr_prgr_data_key__ == progress_key);
        assert(!erts_thr_progress_data() && erts_thr_progress_equal(erts_thr_progress_current(), initial));
    } else {
        observe();
    }
    const char *operation = (CASE == 141 || CASE == 142) ? "function=create thread specific data key error=11" :
        (CASE == 138 || CASE == 140) ? "function=pre-initialize process error=22" :
                                      "function=pre-initialize thread progress error=22";
    assert(strstr(diagnostic, operation));
    static const char marker[] = "ERTS EARLY STATE rejected publication preserves registrations one report and terminal abort PASS\n";
    assert(__real_knytos_console_write(marker, sizeof(marker)-1) == KNYTOS_OK);
    __real_abort();
}

static void finalizer(void)
{
    static const char marker[] = "ERTS EARLY STATE unexpected finalizer\n";
    __real_knytos_console_write(marker, sizeof(marker)-1);
}

static void *worker(void *argument)
{
    expected_blocks = blocks();
    if (CASE == 139) erts_thr_progress_pre_init();
    if (CASE == 140) erts_pre_init_process();
    observe();
    *(unsigned *)argument = 42;
    return argument;
}

int main(void)
{
    assert(blocks() == 0);
    if (CASE != 136) assert(atexit(finalizer) == 0);
    erts_term_init();
    erts_thr_init_data_t early = ERTS_THR_INIT_DATA_DEF_INITER;
    erts_thr_init(&early);
    expected_blocks = blocks();
    assert(expected_blocks == 0);
    erts_thr_progress_pre_init();
    initial = erts_thr_progress_current();
    erts_pre_init_process();
    assert(progress_attempts == 1 && process_attempts == 1 && progress_key && process_key);
    observe();
    if (CASE == 137 || CASE == 143) erts_thr_progress_pre_init();
    if (CASE == 138) erts_pre_init_process();
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads = 1; late.reader_groups = 1;
    assert(ethr_late_init(&late) == 0);
    unsigned value = 0;
    ethr_tid tid;
    assert(ethr_thr_create(&tid, worker, &value, NULL) == 0);
    void *result = NULL;
    assert(ethr_thr_join(tid, &result) == 0 && result == &value && value == 42);
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    observe();
    assert(blocks() == 0 && progress_attempts == 1 && process_attempts == 1);
    puts("ERTS EARLY STATE common term progress process startup worker exact join and zero heap owners PASS");
    return 0;
}
