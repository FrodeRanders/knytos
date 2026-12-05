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
#define GET_ERL_ALLOC_UTIL_IMPL
#include "erl_alloc_util.h"
#pragma GCC diagnostic pop

#ifndef CASE
#define CASE 116
#endif

static int fail_malloc, fail_resize, fail_aligned;
static unsigned malloc_calls, resize_calls, aligned_calls;
void *__real_malloc(size_t);
void *__real_realloc(void *, size_t);
void *__real_knytos_aligned_alloc(size_t, size_t);
void *__wrap_malloc(size_t);
void *__wrap_realloc(void *, size_t);
void *__wrap_knytos_aligned_alloc(size_t, size_t);

void *__wrap_malloc(size_t size)
{
    ++malloc_calls;
    if (fail_malloc) { fail_malloc = 0; errno = ENOMEM; return NULL; }
    return __real_malloc(size);
}

void *__wrap_realloc(void *pointer, size_t size)
{
    ++resize_calls;
    if (fail_resize) { fail_resize = 0; errno = ENOMEM; return NULL; }
    return __real_realloc(pointer, size);
}

void *__wrap_knytos_aligned_alloc(size_t alignment, size_t size)
{
    ++aligned_calls;
    if (fail_aligned) { fail_aligned = 0; errno = ENOMEM; return NULL; }
    return __real_knytos_aligned_alloc(alignment, size);
}

static struct knytos_allocation_stats stats(void)
{
    struct knytos_allocation_stats s;
    assert(knytos_allocation_stats(&s) == KNYTOS_OK);
    return s;
}

static void exercise(void)
{
    assert(stats().blocks == 0);
    erts_sys_alloc_init(); erts_sys_alloc_init();
    fail_malloc = 1;
    assert(erts_sys_alloc(0, NULL, 17) == NULL && errno == ENOMEM && !fail_malloc && stats().blocks == 0);
    unsigned char *p = erts_sys_alloc(0, NULL, 17);
    assert(p && stats().blocks == 1);
    memset(p, 0xa5, 17);
    fail_resize = 1;
    assert(erts_sys_realloc(0, NULL, p, 139) == NULL && !fail_resize && stats().blocks == 1);
    for (unsigned i=0; i<17; ++i) assert(p[i] == 0xa5);
    p = erts_sys_realloc(0, NULL, p, 139);
    assert(p && stats().blocks == 1);
    for (unsigned i=0; i<17; ++i) assert(p[i] == 0xa5);
    p = erts_sys_realloc(0, NULL, p, 5);
    assert(p);
    for (unsigned i=0; i<5; ++i) assert(p[i] == 0xa5);
    assert(erts_sys_realloc(0, NULL, p, 0) == NULL && stats().blocks == 0);
    p = erts_sys_realloc(0, NULL, NULL, 9);
    assert(p); erts_sys_free(0, NULL, p);
    p = erts_sys_alloc(0, NULL, 0);
    assert(p); erts_sys_free(0, NULL, p); erts_sys_free(0, NULL, NULL);

    unsigned before = aligned_calls;
    assert(!erts_sys_aligned_alloc(0, 1) && errno == EINVAL);
    assert(!erts_sys_aligned_alloc(3, 1) && errno == EINVAL);
    assert(!erts_sys_aligned_alloc(64, SIZE_MAX) && errno == ENOMEM);
    assert(aligned_calls == before && stats().blocks == 0);
    p = erts_sys_aligned_alloc(64, 17);
    assert(p && !((UWord)p & 63) && stats().requested_bytes == 17);
    memset(p, 0x5a, 17);
    fail_aligned = 1;
    assert(!erts_sys_aligned_realloc(64, p, 139, 17) && !fail_aligned && stats().blocks == 1);
    for (unsigned i=0; i<17; ++i) assert(p[i] == 0x5a);
    before = aligned_calls;
    assert(!erts_sys_aligned_realloc(64, p, SIZE_MAX, 17) && aligned_calls == before && stats().blocks == 1);
    p = erts_sys_aligned_realloc(64, p, 139, 17);
    assert(p && !((UWord)p & 63) && stats().blocks == 1 && stats().requested_bytes == 139);
    for (unsigned i=0; i<17; ++i) assert(p[i] == 0x5a);
    p = erts_sys_aligned_realloc(64, p, 5, 139);
    assert(p && !((UWord)p & 63));
    for (unsigned i=0; i<5; ++i) assert(p[i] == 0x5a);
    p = erts_sys_aligned_realloc(64, p, 0, 5);
    assert(p && stats().blocks == 1 && stats().requested_bytes == 0);
    erts_sys_aligned_free(64, p); erts_sys_aligned_free(64, NULL);
    p = erts_sys_aligned_realloc(64, NULL, 17, 0);
    assert(p); erts_sys_aligned_free(64, p);
    p = erts_sys_aligned_alloc(1, 7);
    assert(p); erts_sys_aligned_free(1, p);
    _Static_assert(ERTS_SA_MB_CARRIERS == 1, "Real aligned carrier layout required");
    _Static_assert(MBC_ABLK_OFFSET_BITS > 0, "Real carrier offset header required");
    p = erts_sys_aligned_alloc(ERTS_SACRR_UNIT_SZ, 1);
    assert(p && !((UWord)p & (ERTS_SACRR_UNIT_SZ-1)));
    memset(p, 0x3c, 1);
    erts_sys_aligned_free(ERTS_SACRR_UNIT_SZ, p);
    assert(stats().blocks == 0 && stats().requested_bytes == 0);
}

static void worker(void *argument)
{
    exercise();
    /* Startup retains this stack borrow through the exact join. */
    *(unsigned *)argument = 42;
}

int main(void)
{
    exercise();
    if (CASE == 117) {
        assert(erts_sys_alloc(0, NULL, 17) && erts_sys_aligned_alloc(64, 17));
        assert(stats().blocks == 2 && stats().requested_bytes == 34);
        puts("ERTS SYS ALLOC retained ordinary and aligned C owners until exit PASS");
        return 0;
    }
    unsigned result = 0;
    assert(knytos_thread_start(1, 1, worker, &result) == KNYTOS_OK);
    assert(knytos_thread_join(1) == KNYTOS_OK && result == 42);
    assert(stats().blocks == 0 && malloc_calls && resize_calls && aligned_calls);
    puts("ERTS SYS ALLOC startup worker alignment failed resize preserves original and zero owners PASS");
    return 0;
}
