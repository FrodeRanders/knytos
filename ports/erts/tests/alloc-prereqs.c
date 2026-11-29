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
#define GET_ERL_BF_ALLOC_IMPL
#include "erl_bestfit_alloc.h"
#define GET_ERL_GF_ALLOC_IMPL
#include "erl_goodfit_alloc.h"
#include "erl_hl_timer.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#include "knytos/ethr_diagnostics.h"

#ifndef CASE
#define CASE 177
#endif

_Static_assert(ERTS_ALC_T2A(ERTS_ALC_T_ETHR_STD) == ERTS_ALC_A_STANDARD,
               "Fixture must use the actual standard allocation type");
_Static_assert(!ERTS_ALC_IS_FIX_TYPE(ERTS_ALC_T_ETHR_STD), "No fixed allocator profile");
struct strategy_owner {
    _Alignas(64) union { BFAllctr_t best; GFAllctr_t good; } state;
    void *payload;
    size_t size;
};
static struct strategy_owner owners[3], snapshots[3];
static unsigned active;
static size_t timer_sizes[3];
static uint64_t retained_blocks;
static unsigned reports, failures, frees, saved_frees, custom_calls;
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

static Allctr_t *allocator(void) { return active == 2 ? &owners[active].state.good.allctr : &owners[active].state.best.allctr; }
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
        if (CASE == 185) return -1;
    }
    return __real_knytos_console_write(p, size);
}
_Noreturn void __wrap_abort(void)
{
    /* Each fatal case has one reporter; its other thread only joins. */
    static int observing;
    if (observing++ || CASE <= 178) __real_abort();
    assert(reports == 1 && blocks() == retained_blocks && frees == saved_frees && !custom_calls);
    assert(!memcmp(snapshots, owners, sizeof(owners)));
    for (unsigned n = 0; n < 3; ++n) {
        active = n;
        assert(allocator()->main_carrier && allocator()->mutex.mtx.native && !allocator()->stopped);
        if (owners[n].payload) check(owners[n].payload, owners[n].size, 0xa7);
    }
    const char *operation = CASE == 179 ? "function=destroy mutex error=16" :
        CASE == 180 ? "function=verify unused allocator error=16" :
        CASE == 181 ? "function=stop local allocator error=22" :
        CASE == 182 ? "function=format best-fit atoms error=22" :
        CASE == 183 ? "function=format good-fit atoms error=22" :
                      "function=size timer allocation type error=22";
    assert(strstr(diagnostic, operation));
    static const char marker[] = "ERTS ALLOC PREREQS terminal failure retains strategies blocks carriers and mutexes PASS\n";
    assert(__real_knytos_console_write(marker, sizeof(marker)-1) == KNYTOS_OK);
    __real_abort();
}
static void finalizer(void)
{
    static const char text[] = "ERTS ALLOC PREREQS unexpected finalizer\n";
    __real_knytos_console_write(text, sizeof(text)-1);
}
static void capture(void)
{
    memcpy(snapshots, owners, sizeof(owners)); retained_blocks = blocks(); saved_frees = frees;
}
static void unexpected_callback(Allctr_t *allctr, Carrier_t *carrier)
{
    (void)allctr; (void)carrier; ++custom_calls; abort();
}
static void sizes(int compare)
{
    const ErtsAlcType_t types[] = {ERTS_ALC_T_LL_PTIMER, ERTS_ALC_T_HL_PTIMER, ERTS_ALC_T_BIF_TIMER};
    uint64_t before = blocks();
    for (unsigned n = 0; n < 3; ++n) {
        size_t size = erts_timer_type_size(types[n]);
        assert(size && size % sizeof(UWord) == 0 && size < 4096);
        if (compare) assert(size == timer_sizes[n]);
        else timer_sizes[n] = size;
    }
    assert(blocks() == before);
}
static void *worker(void *argument)
{
    assert(argument == owners);
    sizes(1);
    if (CASE == 183) {
        active = 2; capture(); Uint words = 0;
        allocator()->info_options(allocator(), "good_", NULL, NULL, NULL, &words);
        __real_abort();
    }
    for (active = 0; active < 3; ++active) {
        struct strategy_owner *owner = &owners[active];
        check(owner->payload, owner->size, 0xa7);
        void *next = resize(owner->payload, 65536);
        assert(next); check(next, owner->size, 0xa7);
        owner->payload = next; owner->size = 65536;
        memset(next, 0xa7, owner->size);
    }
    return argument;
}

static void exercise(void)
{
    uint64_t baseline = blocks();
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
    assert(!live(0) && !live(1) && blocks() == baseline);
    for (unsigned n = 0; n < 8; ++n) { pieces[n] = allocate(12000); memset(pieces[n], n, 12000); }
    assert(live(0) == 8 && !live(1) && blocks() > baseline);
    for (unsigned n = 0; n < 8; ++n) { check(pieces[n], 12000, n); release(pieces[n]); }
    assert(!live(0) && !live(1) && blocks() == baseline);
    p = allocate(8192); memset(p, 0x6c, 8192);
    p = resize(p, 65536); assert(p); check(p, 8192, 0x6c);
    assert(!live(0) && live(1) == 1 && blocks() == baseline+1);
    p = resize(p, 131072); assert(p); check(p, 8192, 0x6c);
    p = resize(p, 128); assert(p); check(p, 128, 0x6c);
    assert(live(0) == 1 && !live(1)); release(p);
    if (CASE == 178) {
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
}

int main(void)
{
    assert(blocks() == 0);
    erts_thr_init_data_t early = ERTS_THR_INIT_DATA_DEF_INITER;
    erts_thr_init(&early);
    AlcUInit_t utility = ERTS_DEFAULT_ALCU_INIT;
    utility.ycs = 4096; erts_alcu_init(&utility); erts_bfalc_init(); erts_gfalc_init();
    sizes(0);
    for (active = 0; active < 3; ++active) {
        AllctrInit_t init = {.name_prefix = "strategy_", .alloc_no = ERTS_ALC_A_STANDARD,
            .alloc_strat = active == 2 ? ERTS_ALC_S_GOODFIT : ERTS_ALC_S_BESTFIT, .ts = 1, .cp = -1, .mmbc0 = 1,
            .sbct = 16*1024, .rsbcst = 20, .rsbcmt = 80, .rmbcmt = 50,
            .mmbcs = 64*1024, .smbcs = 64*1024, .lmbcs = 64*1024,
            .mbcgs = 10, .acnl = 1000};
        BFAllctrInit_t best = {.ao = active == 1};
        GFAllctrInit_t good = ERTS_DEFAULT_GF_ALLCTR_INIT;
        Allctr_t *created = active == 2 ? erts_gfalc_start(&owners[active].state.good, &good, &init) :
                                         erts_bfalc_start(&owners[active].state.best, &best, &init);
        assert(created == allocator() && !created->atags && !created->fix && !created->t);
        assert(blocks() == 1+2*(active+1));
        exercise();
        owners[active].size = 1024; owners[active].payload = allocate(1024);
        memset(owners[active].payload, 0xa7, 1024);
    }
    if (CASE >= 179) assert(atexit(finalizer) == 0);
    if (CASE >= 179 && CASE != 183) {
        active = 2;
        if (CASE == 179) {
            release(owners[2].payload); owners[2].payload = NULL; owners[2].size = 0;
            erts_mtx_lock(&allocator()->mutex);
        }
        if (CASE == 181) allocator()->destroying_mbc = unexpected_callback;
        capture();
        if (CASE <= 181) erts_alcu_stop(allocator());
        if (CASE == 182) {
            active = 0; Uint words = 0;
            allocator()->info_options(allocator(), "best_", NULL, NULL, NULL, &words);
        }
        if (CASE >= 184) (void)erts_timer_type_size((ErtsAlcType_t)UINT32_MAX);
        __real_abort();
    }
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads = 1; late.reader_groups = 1;
    assert(ethr_late_init(&late) == 0);
    ethr_tid tid;
    assert(ethr_thr_create(&tid, worker, owners, NULL) == 0);
    void *returned = NULL;
    assert(ethr_thr_join(tid, &returned) == 0 && returned == owners);
    /* Exact join ends all worker borrows of the complete strategy owners. */
    for (active = 0; active < 3; ++active) {
        check(owners[active].payload, owners[active].size, 0xa7);
        release(owners[active].payload); owners[active].payload = NULL;
        assert(!live(0) && !live(1));
    }
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    assert(blocks() == 7);
    for (active = 0; active < 3; ++active) {
        erts_alcu_stop(allocator());
        assert(blocks() == 5-2*active && allocator()->stopped && !allocator()->main_carrier &&
               !allocator()->mutex.mtx.native && !allocator()->mbc_list.first && !allocator()->sbc_list.first);
    }
    assert(!owners[2].state.good.last_aux_mbc_start && !owners[2].state.good.last_aux_mbc_end);
    puts(CASE == 178 ? "ERTS ALLOC PREREQS best address-best good fit failed resize retained data exact join stop PASS" :
         "ERTS ALLOC PREREQS best address-best good fit common blocks timer sizes exact join stop PASS");
    return 0;
}
