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
#define GET_ERL_AF_ALLOC_IMPL
#include "erl_afit_alloc.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 186
#endif

static _Alignas(64) struct {
    AFAllctr_t instance;
    void *payload;
} owner;
static Allctr_t snapshot;
static uint64_t retained_blocks;
static unsigned reports, frees;
static char diagnostic[241], long_format[300];

int32_t __real_knytos_console_write(const void *, size_t);
int32_t __wrap_knytos_console_write(const void *, size_t);
void __real_erts_sys_aligned_free(UWord, void *);
void __wrap_erts_sys_aligned_free(UWord, void *);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);

static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    return stats.blocks;
}
void __wrap_erts_sys_aligned_free(UWord alignment, void *pointer)
{
    ++frees;
    __real_erts_sys_aligned_free(alignment, pointer);
}
int32_t __wrap_knytos_console_write(const void *bytes, size_t size)
{
    if (size >= 7 && !memcmp(bytes, "[erts] ", 7)) {
        assert(size <= 240 && ((const char *)bytes)[size-1] == '\n');
        memcpy(diagnostic, bytes, size); diagnostic[size] = 0; ++reports;
        if (CASE == 191) return -1;
    }
    return __real_knytos_console_write(bytes, size);
}
_Noreturn void __wrap_abort(void)
{
    /* A failing observer terminates without recursively reporting success. */
    static int observing;
    if (observing++) __real_abort();
    assert(reports == 1 && !frees && blocks() == retained_blocks);
    assert(!memcmp(&snapshot, &owner.instance.allctr, sizeof(snapshot)));
    assert(owner.instance.allctr.main_carrier && !owner.instance.allctr.stopped);
    assert(ethr_mutex_trylock(&owner.instance.allctr.mutex.mtx) == EBUSY);
    for (unsigned n = 0; n < 1024; ++n) assert(((unsigned char *)owner.payload)[n] == 0x9c);
    if (CASE == 186)
        assert(strstr(diagnostic, "code=-2147483648 flush=0 initialized=0 message=scalar -2147483648 4294967295 %"));
    if (CASE == 187)
        assert(strstr(diagnostic, "code=0 flush=0 initialized=0 message=worker?owner"));
    if (CASE == 188)
        assert(strstr(diagnostic, "code=17 flush=1 initialized=0 message=QQQ") && strstr(diagnostic, "..."));
    if (CASE == 189)
        assert(strstr(diagnostic, "initialized=1 message=initialized marker"));
    if (CASE == 190)
        assert(strstr(diagnostic, "message=[unsupported %T]"));
    if (CASE == 191)
        assert(strstr(diagnostic, "message=(null)"));
    if (CASE == 192)
        assert(strstr(diagnostic, "function=complete native exit without request error=22"));
    static const char marker[] = "ERTS TERMINAL EXIT bounded request retains held mutex carrier block and data PASS\n";
    assert(__real_knytos_console_write(marker, sizeof(marker)-1) == KNYTOS_OK);
    __real_abort();
}
static void finalizer(void)
{
    static const char marker[] = "ERTS TERMINAL EXIT unexpected finalizer\n";
    __real_knytos_console_write(marker, sizeof(marker)-1);
}
static void capture(void)
{
    snapshot = owner.instance.allctr; retained_blocks = blocks();
}
static void *worker(void *argument)
{
    assert(argument == &owner);
    capture();
    /* A zero status is still whole-domain abort in the native terminal profile. */
    erts_exit(0, "%s", "worker\nowner");
}
int main(void)
{
    assert(blocks() == 0 && erts_initialized == 0);
    erts_thr_init_data_t early = ERTS_THR_INIT_DATA_DEF_INITER;
    erts_thr_init(&early);
    AlcUInit_t utility = ERTS_DEFAULT_ALCU_INIT;
    utility.ycs = 4096; erts_alcu_init(&utility); erts_afalc_init();
    AllctrInit_t init = {.name_prefix = "exit_", .alloc_no = ERTS_ALC_A_STANDARD,
        .alloc_strat = ERTS_ALC_S_AFIT, .ts = 1, .cp = -1, .mmbc0 = 1,
        .sbct = 16*1024, .rsbcst = 20, .rsbcmt = 80, .rmbcmt = 50,
        .mmbcs = 64*1024, .smbcs = 64*1024, .lmbcs = 64*1024,
        .mbcgs = 10, .acnl = 1000};
    AFAllctrInit_t strategy = ERTS_DEFAULT_AF_ALLCTR_INIT;
    assert(erts_afalc_start(&owner.instance, &strategy, &init) == &owner.instance.allctr);
    owner.payload = erts_alcu_alloc_ts(ERTS_ALC_T_ETHR_STD, &owner.instance.allctr, 1024);
    assert(owner.payload && blocks() == 3); memset(owner.payload, 0x9c, 1024);
    assert(atexit(finalizer) == 0);
    if (CASE == 187) {
        ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
        late.main_threads = 1; late.reader_groups = 1;
        assert(ethr_late_init(&late) == 0);
        erts_mtx_lock(&owner.instance.allctr.mutex);
        ethr_tid tid;
        assert(ethr_thr_create(&tid, worker, &owner, NULL) == 0);
        /* Exact join retains the entire argument/allocator owner. The worker
         * aborts the domain; main cannot treat readiness as borrow completion. */
        ethr_thr_join(tid, NULL);
        __real_abort();
    }
    erts_mtx_lock(&owner.instance.allctr.mutex);
    capture();
    if (CASE == 186) erts_exit(INT_MIN, "scalar %d %u %%", INT_MIN, UINT_MAX);
    if (CASE == 188) {
        memset(long_format, 'Q', sizeof(long_format)-1);
        erts_flush_exit(17, long_format);
    }
    if (CASE == 189) {
        /* Injected phase marker only: no initialized scheduler/NIF state. */
        erts_initialized = 1;
        erts_exit(ERTS_DUMP_EXIT, "initialized marker");
    }
    if (CASE == 190) erts_exit(1, "%T"); /* Unsupported type: no argument is read. */
    if (CASE == 191) erts_exit(1, NULL);
    if (CASE == 192) erts_exit_epilogue(1);
    __real_abort();
}
