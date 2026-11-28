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
#define GET_ERL_AF_ALLOC_IMPL
#include "erl_afit_alloc.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 145
#endif

_Static_assert(ERTS_SA_MB_CARRIERS && ERTS_HAVE_ERTS_SYS_ALIGNED_ALLOC, "native aligned carriers required");

enum { MAX_PREFIX = MAX_ATOM_CHARACTERS - (sizeof("realloc") - 1) };
/* Every instance and borrowed name stays live through normal C-runtime exit.
 * These are distinct fresh instances; none is restarted or manually freed. */
static _Alignas(64) AFAllctr_t instances[6], attempt;
static char empty[] = "", short_name[] = "native_", exact[MAX_PREFIX+1];
static char excessive[MAX_PREFIX+2], unterminated[MAX_PREFIX+1];
static AllctrInit_t input, original;
static unsigned mutex_attempts, mutex_destroys, carrier_attempts, reports, prefix_strlen;
static int armed;
static uint64_t expected_blocks;
static char diagnostic[241];

int __real_ethr_mutex_init(ethr_mutex *);
int __real_ethr_mutex_destroy(ethr_mutex *);
void *__real_erts_sys_aligned_alloc(UWord, UWord);
size_t __real_strlen(const char *);
int32_t __real_knytos_console_write(const void *, size_t);
_Noreturn void __real_abort(void);
int __wrap_ethr_mutex_init(ethr_mutex *);
int __wrap_ethr_mutex_destroy(ethr_mutex *);
void *__wrap_erts_sys_aligned_alloc(UWord, UWord);
size_t __wrap_strlen(const char *);
int32_t __wrap_knytos_console_write(const void *, size_t);
_Noreturn void __wrap_abort(void);

static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    return stats.blocks;
}

static int is_instance_mutex(ethr_mutex *mutex)
{
    if (mutex == &attempt.allctr.mutex.mtx) return 1;
    for (unsigned n = 0; n < 6; ++n)
        if (mutex == &instances[n].allctr.mutex.mtx) return 1;
    return 0;
}

int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    if (is_instance_mutex(mutex)) {
        ++mutex_attempts;
        if (armed && CASE == 151) return ENOMEM;
    }
    return __real_ethr_mutex_init(mutex);
}

int __wrap_ethr_mutex_destroy(ethr_mutex *mutex)
{
    if (is_instance_mutex(mutex)) ++mutex_destroys;
    return __real_ethr_mutex_destroy(mutex);
}

void *__wrap_erts_sys_aligned_alloc(UWord alignment, UWord size)
{
    ++carrier_attempts;
    if (armed && CASE == 149) return NULL;
    return __real_erts_sys_aligned_alloc(alignment, size);
}

size_t __wrap_strlen(const char *s)
{
    if (s == exact || s == excessive || s == unterminated || s == empty || s == short_name)
        ++prefix_strlen;
    return __real_strlen(s);
}

int32_t __wrap_knytos_console_write(const void *bytes, size_t length)
{
    static const char prefix[] = "[erts] fatal error";
    if (length >= sizeof(prefix)-1 && !memcmp(bytes, prefix, sizeof(prefix)-1)) {
        assert(length <= 240 && ((const char *)bytes)[length-1] == '\n');
        memcpy(diagnostic, bytes, length); diagnostic[length] = 0;
        ++reports;
        if (CASE == 150) return -1;
    }
    return __real_knytos_console_write(bytes, length);
}

static AllctrInit_t configuration(char *prefix)
{
    /* Explicit bounded profile. Unnamed fields, including the optional
     * carrier callbacks, are zero: the real default callbacks are selected. */
    return (AllctrInit_t){.name_prefix = prefix, .alloc_no = ERTS_ALC_A_STANDARD,
        .alloc_strat = ERTS_ALC_S_AFIT, .ts = 1, .cp = -1, .mmbc0 = 1,
        .sbct = 512*1024, .rsbcst = 20, .rsbcmt = 80, .rmbcmt = 50,
        .mmbcs = 64*1024, .smbcs = 64*1024, .lmbcs = 64*1024,
        .mbcgs = 10, .acnl = 1000};
}

static void observe(AFAllctr_t *instance)
{
    Allctr_t *allctr = &instance->allctr;
    assert(allctr->main_carrier && allctr->main_carrier == allctr->mbc_list.first);
    assert(allctr->mbc_list.last == allctr->main_carrier && instance->free_list);
    assert(!allctr->sbc_list.first && !allctr->sbc_list.last && !allctr->dd.use);
    assert(allctr->cpool.carrier_pool == -1 && allctr->thread_safe && !allctr->atoms_initialized);
    assert(allctr->mbcs.carriers[ERTS_CRR_ALLOC_SYS].no == 1);
    assert(allctr->mbcs.carriers[ERTS_CRR_ALLOC_SYS].size == 64*1024);
    assert(allctr->mbcs.blocks[ERTS_ALC_A_STANDARD-ERTS_ALC_A_MIN].curr.no == 0);
    assert(erts_mtx_trylock(&allctr->mutex) == 0);
    erts_mtx_unlock(&allctr->mutex);
}

static void construct(unsigned number, char *prefix)
{
    AllctrInit_t init = configuration(prefix), saved;
    memcpy(&saved, &init, sizeof(init));
    AFAllctrInit_t strategy = ERTS_DEFAULT_AF_ALLCTR_INIT;
    uint64_t before = blocks();
    unsigned old_mutexes = mutex_attempts, old_carriers = carrier_attempts;
    assert(erts_afalc_start(&instances[number], &strategy, &init) == &instances[number].allctr);
    assert(!memcmp(&init, &saved, sizeof(init)));
    assert(blocks() == before+2 && mutex_attempts == old_mutexes+1 && carrier_attempts == old_carriers+1);
    assert(instances[number].allctr.name_prefix == prefix && !prefix_strlen && !mutex_destroys);
    observe(&instances[number]);
}

_Noreturn void __wrap_abort(void)
{
    assert(CASE != 145 && reports == 1 && !mutex_destroys && !prefix_strlen);
    assert(!memcmp(&input, &original, sizeof(input)));
    observe(&instances[0]);
    assert(blocks() == expected_blocks + (CASE == 149 ? 1u : 0u));
    assert(mutex_attempts == ((CASE == 149 || CASE == 151) ? 2u : 1u));
    assert(carrier_attempts == (CASE == 149 ? 2u : 1u));
    const char *operation = CASE == 148 ? "function=align allocator instance error=22" :
        CASE == 149 ? "function=create allocator main carrier error=12" :
        CASE == 151 ? "function=initialize mutex error=12" :
        CASE == 152 ? "function=format adaptive-fit atoms error=22" :
        CASE == 153 ? "function=configure allocator migration error=22" :
        CASE >= 154 ? "function=prepare allocator instance error=22" :
                      "function=validate allocator name error=22";
    assert(strstr(diagnostic, operation));
    assert(!attempt.allctr.main_carrier && !attempt.allctr.mbc_list.first);
    if (CASE == 149) {
        /* Borrow the prepared mutex to prove it survives carrier rejection.
         * Its complete instance remains live through the real abort. */
        assert(attempt.allctr.thread_safe && erts_mtx_trylock(&attempt.allctr.mutex) == 0);
        erts_mtx_unlock(&attempt.allctr.mutex);
    }
    static const char marker[] = "ERTS AFIT START rejected preparation retains prior carrier input and mutex one report terminal abort PASS\n";
    assert(__real_knytos_console_write(marker, sizeof(marker)-1) == KNYTOS_OK);
    __real_abort();
}

static void finalizer(void)
{
    static const char marker[] = "ERTS AFIT START unexpected finalizer\n";
    __real_knytos_console_write(marker, sizeof(marker)-1);
}

static void *worker(void *argument)
{
    if (CASE == 147) {
        input = configuration(unterminated);
        memcpy(&original, &input, sizeof(input));
        expected_blocks = blocks();
        armed = 1;
        AFAllctrInit_t strategy = ERTS_DEFAULT_AF_ALLCTR_INIT;
        erts_afalc_start(&attempt, &strategy, &input);
        abort();
    }
    construct(3, empty); construct(4, short_name); construct(5, exact);
    *(unsigned *)argument = 42;
    return argument;
}

int main(void)
{
    memset(exact, 'x', MAX_PREFIX);
    memset(excessive, 'x', MAX_PREFIX+1);
    memset(unterminated, 'x', sizeof(unterminated));
    if (CASE != 145) assert(atexit(finalizer) == 0);
    assert(blocks() == 0);
    erts_thr_init_data_t early = ERTS_THR_INIT_DATA_DEF_INITER;
    erts_thr_init(&early);
    AlcUInit_t utility = ERTS_DEFAULT_ALCU_INIT;
    utility.ycs = 4096;
    erts_alcu_init(&utility);
    erts_afalc_init();
    assert(blocks() == 1);
    construct(0, short_name);
    if (CASE != 145 && CASE != 147) {
        input = configuration(excessive);
        memcpy(&original, &input, sizeof(input));
        expected_blocks = blocks();
        armed = 1;
        AFAllctrInit_t strategy = ERTS_DEFAULT_AF_ALLCTR_INIT;
        if (CASE == 148) erts_alcu_start((Allctr_t *)((char *)&attempt.allctr+1), &input);
        if (CASE == 154) erts_alcu_start(NULL, &input);
        if (CASE == 155) erts_alcu_start(&attempt.allctr, NULL);
        if (CASE == 152) {
            Uint words = 0;
            instances[0].allctr.info_options(&instances[0].allctr, short_name, NULL, NULL, NULL, &words);
        }
        if (CASE == 149 || CASE == 151 || CASE == 153) {
            input = configuration(short_name);
            if (CASE == 153) { input.ts = 0; input.acul = 1; input.acnl = 1; input.cp = 0; }
            memcpy(&original, &input, sizeof(input));
        }
        erts_afalc_start(&attempt, &strategy, &input);
        abort();
    }
    if (CASE == 145) {
        construct(1, empty); construct(2, exact);
        AllctrInit_t absent = configuration(NULL), saved;
        memcpy(&saved, &absent, sizeof(saved));
        AFAllctrInit_t strategy = ERTS_DEFAULT_AF_ALLCTR_INIT;
        uint64_t before = blocks();
        assert(!erts_afalc_start(&attempt, &strategy, &absent));
        assert(blocks() == before && !memcmp(&absent, &saved, sizeof(saved)));
    }
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads = 1; late.reader_groups = 1;
    assert(ethr_late_init(&late) == 0);
    unsigned value = 0;
    ethr_tid tid;
    assert(ethr_thr_create(&tid, worker, &value, NULL) == 0);
    void *result = NULL;
    assert(ethr_thr_join(tid, &result) == 0 && result == &value && value == 42);
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    for (unsigned n = 0; n < 6; ++n) observe(&instances[n]);
    assert(blocks() == 13 && mutex_attempts == 6 && carrier_attempts == 6 && !mutex_destroys && !prefix_strlen);
    puts("ERTS AFIT START common constructors exact-fit names first carriers worker exact join retained owners PASS");
    return 0;
}
