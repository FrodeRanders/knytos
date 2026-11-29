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
#include "knytos/ethr_diagnostics.h"

#ifndef CASE
#define CASE 169
#endif

_Static_assert(ERTS_ALC_T2A(ERTS_ALC_T_ETHR_STD) == ERTS_ALC_A_STANDARD,
               "Fixture must use the actual standard allocation type");
_Static_assert(!ERTS_ALC_IS_FIX_TYPE(ERTS_ALC_T_ETHR_STD), "No fixed allocator profile");
static _Alignas(64) AFAllctr_t instance;
static Allctr_t snapshot;
static void *borrowed;
static size_t borrowed_size;
static uint64_t retained_blocks;
static unsigned reports, failures, frees, saved_frees;
static int reject_alloc, reject_realloc;
static char diagnostic[241];

void *__real_erts_sys_alloc(ErtsAlcType_t, void *, Uint);
void *__real_erts_sys_realloc(ErtsAlcType_t, void *, void *, Uint);
void __real_erts_sys_free(ErtsAlcType_t, void *, void *);
int32_t __real_knytos_console_write(const void *, size_t);
_Noreturn void __real_abort(void);
void *__wrap_erts_sys_alloc(ErtsAlcType_t, void *, Uint);
void *__wrap_erts_sys_realloc(ErtsAlcType_t, void *, void *, Uint);
void __wrap_erts_sys_free(ErtsAlcType_t, void *, void *);
int32_t __wrap_knytos_console_write(const void *, size_t);
_Noreturn void __wrap_abort(void);

/* These real providers close the public block API's retained dependencies.
 * This tags-off/fixed-off local profile must never enter uninitialized NIF
 * or common time-supervisor state. No provider or dispatch table is faked. */
Module *__real_erts_nif_get_module(const struct erl_module_nif *);
Module *__wrap_erts_nif_get_module(const struct erl_module_nif *);
ErtsMonotonicTime __real_erts_get_monotonic_time(ErtsSchedulerData *);
ErtsMonotonicTime __wrap_erts_get_monotonic_time(ErtsSchedulerData *);
Module *__wrap_erts_nif_get_module(const struct erl_module_nif *owner)
{
    __real_abort();
    return __real_erts_nif_get_module(owner);
}
ErtsMonotonicTime __wrap_erts_get_monotonic_time(ErtsSchedulerData *scheduler)
{
    __real_abort();
    return __real_erts_get_monotonic_time(scheduler);
}

static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    return stats.blocks;
}

static Allctr_t *allocator(void) { return &instance.allctr; }
static void *allocate(size_t size)
{
    void *p = erts_alcu_alloc_ts(ERTS_ALC_T_ETHR_STD, allocator(), size);
    assert(p && !((uintptr_t)p % sizeof(UWord)));
    return p;
}
static void release(void *p) { erts_alcu_free_ts(ERTS_ALC_T_ETHR_STD, allocator(), p); }
static void *resize(void *p, size_t size)
{
    return erts_alcu_realloc_ts(ERTS_ALC_T_ETHR_STD, allocator(), p, size);
}
static void check(const void *p, size_t size, unsigned char value)
{
    for (size_t n = 0; n < size; ++n) assert(((const unsigned char *)p)[n] == value);
}
static UWord live(int single)
{
    unsigned index = ERTS_ALC_A_STANDARD - ERTS_ALC_A_MIN;
    return (single ? allocator()->sbcs : allocator()->mbcs).blocks[index].curr.no;
}

void *__wrap_erts_sys_alloc(ErtsAlcType_t type, void *extra, Uint size)
{
    if (reject_alloc) { ++failures; return NULL; }
    return __real_erts_sys_alloc(type, extra, size);
}
void *__wrap_erts_sys_realloc(ErtsAlcType_t type, void *extra, void *p, Uint size)
{
    if (reject_realloc) { ++failures; return NULL; }
    return __real_erts_sys_realloc(type, extra, p, size);
}
void __wrap_erts_sys_free(ErtsAlcType_t type, void *extra, void *p)
{
    ++frees;
    __real_erts_sys_free(type, extra, p);
}
int32_t __wrap_knytos_console_write(const void *p, size_t size)
{
    if (size >= 7 && !memcmp(p, "[erts] ", 7)) {
        assert(size <= 240 && ((const char *)p)[size-1] == '\n');
        memcpy(diagnostic, p, size); diagnostic[size] = 0;
        ++reports;
        if (CASE == 176) return -1;
    }
    return __real_knytos_console_write(p, size);
}
_Noreturn void __wrap_abort(void)
{
    /* Each fatal case has one reporter; its other thread only joins. */
    static int observing;
    if (observing++) __real_abort();
    if (CASE <= 170) __real_abort();
    assert(reports == 1 && blocks() == retained_blocks && frees == saved_frees);
    assert(!memcmp(&snapshot, allocator(), sizeof(snapshot)));
    assert(allocator()->main_carrier && allocator()->mutex.mtx.native && !allocator()->stopped);
    check(borrowed, borrowed_size, 0xa7);
    if (CASE <= 172) assert(strstr(diagnostic, "function=verify unused allocator error=16"));
    else if (CASE <= 174) assert(strstr(diagnostic, "[erts] assertion failed") &&
                               strstr(diagnostic, "expression=0"));
    else {
        assert(strstr(diagnostic, CASE == 175 ? "source=runtime" : "source=os"));
        assert(strstr(diagnostic, "previous=9223372036854775807 current=-9223372036854775808"));
    }
    static const char marker[] = "ERTS BLOCK ALLOC terminal failure retains real block carrier mutex and data PASS\n";
    assert(__real_knytos_console_write(marker, sizeof(marker)-1) == KNYTOS_OK);
    __real_abort();
}
static void finalizer(void)
{
    static const char text[] = "ERTS BLOCK ALLOC unexpected finalizer\n";
    __real_knytos_console_write(text, sizeof(text)-1);
}
static void capture(void)
{
    snapshot = *allocator(); retained_blocks = blocks(); saved_frees = frees;
}
static void *worker(void *arg)
{
    assert(arg == allocator());
    check(borrowed, borrowed_size, 0xa7);
    if (CASE == 174) { capture(); ERTS_ASSERT(0); __real_abort(); }
    void *next = resize(borrowed, 65536);
    assert(next); check(next, borrowed_size, 0xa7);
    borrowed = next; borrowed_size = 65536;
    memset(borrowed, 0xa7, borrowed_size);
    return arg;
}

int main(void)
{
    assert(blocks() == 0);
    erts_thr_init_data_t early = ERTS_THR_INIT_DATA_DEF_INITER;
    erts_thr_init(&early);
    AlcUInit_t utility = ERTS_DEFAULT_ALCU_INIT;
    utility.ycs = 4096; erts_alcu_init(&utility); erts_afalc_init();
    AllctrInit_t init = {.name_prefix = "block_", .alloc_no = ERTS_ALC_A_STANDARD,
        .alloc_strat = ERTS_ALC_S_AFIT, .ts = 1, .cp = -1, .mmbc0 = 1,
        .sbct = 16*1024, .rsbcst = 20, .rsbcmt = 80, .rmbcmt = 50,
        .mmbcs = 64*1024, .smbcs = 64*1024, .lmbcs = 64*1024,
        .mbcgs = 10, .acnl = 1000};
    AFAllctrInit_t strategy = ERTS_DEFAULT_AF_ALLCTR_INIT;
    assert(erts_afalc_start(&instance, &strategy, &init) == allocator());
    assert(blocks() == 3 && !allocator()->atags && !allocator()->fix && !allocator()->t);
    release(NULL);
    assert(!erts_alcu_alloc_ts(ERTS_ALC_T_ETHR_STD, allocator(), ~(Uint)0));
    void *zero = allocate(0); release(zero); /* OTP's ALLOC_ZERO_EQ_NULL is zero. */
    void *p = resize(NULL, 64); assert(p); memset(p, 0x5a, 64);
    p = resize(p, 0); assert(p); release(p);
    void *pieces[32];
    for (unsigned n = 0; n < 32; ++n) { pieces[n] = allocate(256+n*8); memset(pieces[n], n, 256+n*8); }
    assert(live(0) == 32 && !live(1));
    for (unsigned n = 0; n < 32; n += 2) { check(pieces[n], 256+n*8, n); release(pieces[n]); }
    for (unsigned n = 0; n < 32; n += 2) { pieces[n] = allocate(128); memset(pieces[n], n, 128); }
    for (unsigned n = 0; n < 32; ++n) { check(pieces[n], n % 2 ? 256+n*8 : 128, n); release(pieces[n]); }
    assert(!live(0) && !live(1) && blocks() == 3);
    for (unsigned n = 0; n < 8; ++n) { pieces[n] = allocate(12000); memset(pieces[n], n, 12000); }
    assert(live(0) == 8 && !live(1) && blocks() > 3);
    for (unsigned n = 0; n < 8; ++n) { check(pieces[n], 12000, n); release(pieces[n]); }
    assert(!live(0) && !live(1) && blocks() == 3);
    p = allocate(8192); memset(p, 0x6c, 8192);
    p = resize(p, 65536); assert(p); check(p, 8192, 0x6c);
    assert(!live(0) && live(1) == 1 && blocks() == 4);
    p = resize(p, 131072); assert(p); check(p, 8192, 0x6c);
    p = resize(p, 128); assert(p); check(p, 128, 0x6c);
    assert(live(0) == 1 && !live(1)); release(p);
    if (CASE == 170) {
        uint64_t before = blocks(); unsigned rejected = failures;
        reject_alloc = 1;
        assert(!erts_alcu_alloc_ts(ERTS_ALC_T_ETHR_STD, allocator(), 65536));
        assert(failures > rejected && blocks() == before && !live(0) && !live(1));
        reject_alloc = 0;
        p = allocate(65536); memset(p, 0xc3, 65536); before = blocks(); rejected = failures;
        reject_realloc = 1;
        assert(!resize(p, 131072));
        assert(failures > rejected && blocks() == before && live(1) == 1);
        check(p, 65536, 0xc3);
        reject_realloc = 0;
        assert(!resize(p, ~(Uint)0) && blocks() == before && live(1) == 1);
        check(p, 65536, 0xc3); release(p);
    }
    borrowed_size = CASE == 172 ? 65536 : 1024;
    borrowed = allocate(borrowed_size); memset(borrowed, 0xa7, borrowed_size);
    if (CASE >= 171) assert(atexit(finalizer) == 0);
    if (CASE >= 171 && CASE != 174) {
        capture();
        if (CASE <= 172) erts_alcu_stop(allocator());
        if (CASE == 173) ERTS_ASSERT(0);
        if (CASE >= 175) knytos_erts_monotonic_fatal(CASE == 176, INT64_MAX, INT64_MIN);
        __real_abort();
    }
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads = 1; late.reader_groups = 1;
    assert(ethr_late_init(&late) == 0);
    ethr_tid tid;
    assert(ethr_thr_create(&tid, worker, allocator(), NULL) == 0);
    void *returned = NULL;
    assert(ethr_thr_join(tid, &returned) == 0 && returned == allocator());
    /* Exact join ends the worker's complete allocator/block borrow. */
    check(borrowed, borrowed_size, 0xa7); release(borrowed); borrowed = NULL;
    assert(!live(0) && !live(1));
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    assert(blocks() == 3);
    erts_alcu_stop(allocator());
    assert(blocks() == 1 && allocator()->stopped && !allocator()->main_carrier &&
           !allocator()->mutex.mtx.native && !allocator()->sbc_list.first && !allocator()->mbc_list.first);
    puts(CASE == 170 ? "ERTS BLOCK ALLOC rejected preparation and resize retain original data exact join local stop PASS" :
         "ERTS BLOCK ALLOC common allocation resize free carriers worker exact join local stop PASS");
    return 0;
}
