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
#define GET_ERL_ALLOC_UTIL_IMPL
#include "erl_alloc_util.h"
#include "erl_sched_spec_pre_alloc.h"
#include "erts_alloc_bootstrap.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 193
#endif

static ErtsAllocatorFunctions_t saved_functions[ERTS_ALC_A_MAX+1];
static ErtsAllocatorInfo_t saved_info[ERTS_ALC_A_MAX+1];
static Allctr_t *attempt;
static Allctr_t saved_attempt;
static void *payload;
static uint64_t retained_blocks;
static unsigned reports, successful_keys, saved_keys, preallocations, saved_preallocations, carrier_frees;
static unsigned resize_rejections;
static int reject_resize;
static char diagnostic[241];

int __real_ethr_tsd_key_create(ethr_tsd_key *, char *);
int __wrap_ethr_tsd_key_create(ethr_tsd_key *, char *);
int __real_erts_alcu_start(Allctr_t *, AllctrInit_t *);
int __wrap_erts_alcu_start(Allctr_t *, AllctrInit_t *);
void *__real_erts_sys_aligned_alloc(UWord, UWord);
void *__wrap_erts_sys_aligned_alloc(UWord, UWord);
void __real_erts_sys_aligned_free(UWord, void *);
void __wrap_erts_sys_aligned_free(UWord, void *);
void *__real_erts_sys_realloc(ErtsAlcType_t, void *, void *, Uint);
void *__wrap_erts_sys_realloc(ErtsAlcType_t, void *, void *, Uint);
erts_sspa_data_t *__real_erts_sspa_create(size_t, int, int, const char *);
erts_sspa_data_t *__wrap_erts_sspa_create(size_t, int, int, const char *);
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
    memcpy(saved_functions, erts_allctrs, sizeof(saved_functions));
    memcpy(saved_info, erts_allctrs_info, sizeof(saved_info));
    retained_blocks = blocks(); saved_keys = successful_keys; saved_preallocations = preallocations;
}
int __wrap_ethr_tsd_key_create(ethr_tsd_key *key, char *name)
{
    if (CASE == 196 && name && !strcmp(name, "erts_alc_data_key")) {
        capture(); return EAGAIN;
    }
    int status = __real_ethr_tsd_key_create(key, name);
    if (!status) ++successful_keys;
    return status;
}
int __wrap_erts_alcu_start(Allctr_t *allctr, AllctrInit_t *init)
{
    /* Borrow the actual global constructor's complete attempt, not a copied
     * owner or a reconstructed allocator. A fatal call never unwinds it. */
    attempt = allctr;
    int result = __real_erts_alcu_start(allctr, init);
    attempt = NULL;
    return result;
}
void *__wrap_erts_sys_aligned_alloc(UWord alignment, UWord size)
{
    if (CASE == 197 && attempt) {
        saved_attempt = *attempt; capture(); return NULL;
    }
    return __real_erts_sys_aligned_alloc(alignment, size);
}
void __wrap_erts_sys_aligned_free(UWord alignment, void *p)
{
    ++carrier_frees;
    __real_erts_sys_aligned_free(alignment, p);
}
void *__wrap_erts_sys_realloc(ErtsAlcType_t type, void *extra, void *p, Uint size)
{
    if (reject_resize) { ++resize_rejections; return NULL; }
    return __real_erts_sys_realloc(type, extra, p, size);
}
erts_sspa_data_t *__wrap_erts_sspa_create(size_t size, int count, int threads, const char *name)
{
    erts_sspa_data_t *owner = __real_erts_sspa_create(size, count, threads, name);
    ++preallocations;
    assert(owner && owner->nthreads == 1 && owner->start < owner->end && !name);
    return owner;
}
int32_t __wrap_knytos_console_write(const void *p, size_t size)
{
    if (size >= 7 && !memcmp(p, "[erts] ", 7)) {
        assert(size <= 240); memcpy(diagnostic, p, size); diagnostic[size] = 0; ++reports;
    }
    return __real_knytos_console_write(p, size);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;
    if (observing++ || CASE == 193) __real_abort();
    assert(reports == 1 && blocks() == retained_blocks && successful_keys == saved_keys);
    assert(preallocations == saved_preallocations && !carrier_frees);
    assert(!memcmp(saved_functions, erts_allctrs, sizeof(saved_functions)));
    assert(!memcmp(saved_info, erts_allctrs_info, sizeof(saved_info)));
    if (CASE == 194 || CASE == 195) {
        assert(preallocations == 1);
        for (unsigned n = 0; n < 1024; ++n) assert(((unsigned char *)payload)[n] == 0x6d);
        assert(strstr(diagnostic, "function=start early allocator prefix error=22"));
    } else if (CASE == 196) {
        assert(!preallocations && strstr(diagnostic, "error=11"));
    } else {
        assert(attempt && attempt->mutex.mtx.native && !attempt->main_carrier);
        /* The provider return completes one failed system-allocation call.
         * Its metric advances before the fatal boundary; ownership does not. */
        Allctr_t expected = saved_attempt;
        ++expected.calls.sys_alloc;
        assert(!memcmp(attempt, &expected, sizeof(expected)));
        assert(strstr(diagnostic, "function=create allocator main carrier error=12"));
    }
    static const char marker[] = "ERTS GLOBAL ALLOC rejected startup retains complete prefix tables registrations and backing PASS\n";
    assert(__real_knytos_console_write(marker, sizeof(marker)-1) == KNYTOS_OK);
    __real_abort();
}
static void finalizer(void)
{
    static const char marker[] = "ERTS GLOBAL ALLOC unexpected finalizer\n";
    __real_knytos_console_write(marker, sizeof(marker)-1);
}
static void check(const void *p, size_t size, unsigned char value)
{
    for (size_t n = 0; n < size; ++n) assert(((const unsigned char *)p)[n] == value);
}
static void *worker(void *argument)
{
    assert(argument == payload); check(payload, 1024, 0x6d);
    if (CASE == 195) { capture(); (void)erts_knytos_bootstrap_allocators(); __real_abort(); }
    void *p = erts_alloc(ERTS_ALC_T_ETHR_STD, 128); memset(p, 0xb2, 128);
    p = erts_realloc(ERTS_ALC_T_ETHR_STD, p, 4096); check(p, 128, 0xb2);
    erts_free(ERTS_ALC_T_ETHR_STD, p);
    return argument;
}
int main(void)
{
    assert(blocks() == 0 && erts_no_schedulers == 0);
    char environment[] = "retained";
    size_t environment_size = sizeof(environment);
    assert(erts_sys_explicit_host_getenv("ERL_THREAD_POOL_SIZE", environment, &environment_size) == 0);
    assert(environment_size == sizeof(environment) && !strcmp(environment, "retained"));
    assert(erts_sys_explicit_host_getenv(NULL, environment, &environment_size) == -1);
    assert(environment_size == sizeof(environment) && !strcmp(environment, "retained"));
    if (CASE != 193) assert(atexit(finalizer) == 0);
    erts_knytos_bootstrap_allocators();
    assert(erts_no_schedulers == 1 && erts_no_dirty_cpu_schedulers == 1
           && erts_no_dirty_io_schedulers == 1 && !erts_no_dirty_alloc_instances);
    assert(preallocations == 1 && !erts_initialized && blocks() > 0);
    for (int n = ERTS_ALC_A_MIN; n <= ERTS_ALC_A_MAX; ++n) {
        assert(erts_allctrs[n].alloc && erts_allctrs[n].realloc && erts_allctrs[n].free);
        assert(!erts_allctrs_info[n].thr_spec);
        if (erts_allctrs_info[n].alloc_util) {
            Allctr_t *allctr = erts_allctrs_info[n].extra;
            assert(allctr && allctr->thread_safe && !allctr->atags && !allctr->fix && !allctr->t);
            assert(!allctr->cpool.util_limit && !allctr->dd.use);
        }
    }
    payload = erts_alloc(ERTS_ALC_T_ETHR_STD, 1024); memset(payload, 0x6d, 1024);
    if (CASE == 194) { capture(); (void)erts_knytos_bootstrap_allocators(); __real_abort(); }
    if (CASE == 193) {
        void *large = erts_alloc(ERTS_ALC_T_ETHR_STD, 1024*1024); memset(large, 0x7e, 1024*1024);
        uint64_t before = blocks(); reject_resize = 1;
        assert(!erts_realloc_fnf(ERTS_ALC_T_ETHR_STD, large, 2*1024*1024));
        assert(resize_rejections && blocks() == before); check(large, 1024*1024, 0x7e);
        reject_resize = 0;
        large = erts_realloc(ERTS_ALC_T_ETHR_STD, large, 2*1024*1024);
        check(large, 1024*1024, 0x7e); erts_free(ERTS_ALC_T_ETHR_STD, large);
    }
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads = 1; late.reader_groups = 1;
    assert(ethr_late_init(&late) == 0);
    ethr_tid tid;
    assert(ethr_thr_create(&tid, worker, payload, NULL) == 0);
    void *returned = NULL;
    assert(ethr_thr_join(tid, &returned) == 0 && returned == payload);
    check(payload, 1024, 0x6d); erts_free(ERTS_ALC_T_ETHR_STD, payload); payload = NULL;
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    /* These global/bootstrap owners have runtime lifetime. Normal C exit owns
     * their plain-backing disposal after this exact worker drain. */
    puts("ERTS GLOBAL ALLOC real early prefix typed dispatch preallocator exact join retained bootstrap owners PASS");
    return 0;
}
