/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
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
#include "erl_alloc.h"
#pragma GCC diagnostic pop

#ifndef CASE
#define CASE 128
#endif

static unsigned char *retained;
static uint64_t expected_blocks;
static char expected[240], observed[240];
static unsigned writes;
static ethr_mutex mutex;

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

int32_t __wrap_knytos_console_write(const void *bytes, size_t length)
{
    static const char prefix[] = "[erts] allocation fatal";
    if (length >= sizeof(prefix)-1 && !memcmp(bytes, prefix, sizeof(prefix)-1)) {
        ++writes;
        assert(length < sizeof(observed) && ((const char *)bytes)[length-1] == '\n');
        memcpy(observed, bytes, length); observed[length] = 0;
        if (CASE == 134) return KNYTOS_UNAVAILABLE;
    }
    return __real_knytos_console_write(bytes, length);
}

_Noreturn void __wrap_abort(void)
{
    assert(writes == 1 && !strcmp(observed, expected));
    assert(blocks() == expected_blocks);
    for (unsigned i = 0; i < 64; ++i) assert(retained[i] == (unsigned char)(i ^ 0x5a));
    static const char marker[] = "ERTS ALLOC FATAL exact scalar context retained owner one report and terminal abort PASS\n";
    assert(__real_knytos_console_write(marker, sizeof(marker)-1) == KNYTOS_OK);
    __real_abort();
}

static void finalizer(void)
{
    static const char marker[] = "ERTS ALLOC FATAL unexpected finalizer\n";
    __real_knytos_console_write(marker, sizeof(marker)-1);
}

static void *worker(void *argument)
{
    /* The containing domain, original C bytes, mutex and stack argument stay
     * live. Startup holds stderr while retaining this worker through join;
     * fatal handling must not use stdio, ordinary worker exit or cleanup. */
    ethr_mutex_lock(argument);
    expected_blocks = blocks();
    erts_alloc_n_enomem(ERTS_ALC_T2N(ERTS_ALC_T_UNDEF), ((Uint)1 << 63)+7);
}

int main(void)
{
    assert(blocks() == 0 && atexit(finalizer) == 0);
    retained = erts_sys_alloc(ERTS_ALC_T_UNDEF, NULL, 64);
    assert(retained && blocks() == 1);
    for (unsigned i = 0; i < 64; ++i) retained[i] = (unsigned char)(i ^ 0x5a);
    expected_blocks = blocks();
    int error = ERTS_ALC_E_NOMEM, operation = ERTS_ALC_O_ALLOC;
    uint32_t type = ERTS_ALC_T2N(ERTS_ALC_T_UNDEF);
    Uint size = ~(Uint)0;
    if (CASE == 129 || CASE == 135) operation = ERTS_ALC_O_REALLOC;
    if (CASE == 130) size = ((Uint)1 << 63)+7;
    if (CASE == 131) { error = ERTS_ALC_E_NOTSUP; operation = ERTS_ALC_O_FREE; type = UINT32_MAX; size = 0; }
    if (CASE == 132) { error = ERTS_ALC_E_NOALLCTR; type = ERTS_ALC_N_MAX+1; size = 0; }
    if (CASE == 133) { error = INT_MIN; operation = INT_MAX; type = ERTS_ALC_N_MAX; size = 0; }
    if (CASE == 134) size = 0;
    if (CASE == 135) size = UINT_MAX;
    int length = snprintf(expected, sizeof(expected), "[erts] allocation fatal error=%d operation=%d type=%u size=%lu\n",
                          error, operation, type, (unsigned long)size);
    assert(length > 0 && (size_t)length < sizeof(expected));
    switch (CASE) {
    case 128:
        assert(!erts_sys_alloc(ERTS_ALC_T_UNDEF, NULL, size));
        erts_alloc_enomem(ERTS_ALC_T_UNDEF, size);
    case 129:
        assert(!erts_sys_realloc(ERTS_ALC_T_UNDEF, NULL, retained, size));
        erts_realloc_enomem(ERTS_ALC_T_UNDEF, retained, size);
    case 130: {
        ethr_init_data early = ETHR_INIT_DATA_DEFAULT_INITER;
        assert(ethr_init(&early) == 0);
        ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
        late.main_threads = 1; late.reader_groups = 1;
        assert(ethr_late_init(&late) == 0 && ethr_mutex_init(&mutex) == 0);
        flockfile(stderr);
        ethr_tid tid;
        assert(ethr_thr_create(&tid, worker, &mutex, NULL) == 0);
        assert(ethr_thr_join(tid, NULL) == 0);
        abort();
    }
    case 131: case 132: case 133:
        /* These contracts have no size vararg. Invalid type numbers must not
         * index uninitialized allocator tables or consume a missing arg. */
        erts_alc_fatal_error(error, operation, (ErtsAlcType_t)type);
    case 134:
        erts_alloc_n_enomem(ERTS_ALC_T2N(ERTS_ALC_T_UNDEF), size);
    case 135:
        erts_realloc_n_enomem(ERTS_ALC_T2N(ERTS_ALC_T_UNDEF), retained, size);
    default:
        abort();
    }
}
