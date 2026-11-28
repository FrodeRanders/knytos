/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
#include <float.h>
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
#include "erl_utils.h"
#include "big.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    return stats.blocks;
}

struct sink { char bytes[128]; size_t length; unsigned calls; int reject; };
static int collect(void *argument, char *bytes, size_t length)
{
    struct sink *sink = argument;
    ++sink->calls;
    assert(length <= sizeof(sink->bytes)-sink->length-1);
    /* A real callback may consume a prefix before rejecting. The formatter
     * must propagate that error, without replay or a rollback claim. */
    if (sink->reject && length) length = 1;
    memcpy(sink->bytes+sink->length, bytes, length);
    sink->length += length; sink->bytes[sink->length] = 0;
    return sink->reject ? -EIO : (int)length;
}

static unsigned grow_calls;
static erts_dsprintf_buf_t *reject_growth(erts_dsprintf_buf_t *buffer, size_t needed)
{
    assert(buffer && needed > buffer->size-buffer->str_len);
    ++grow_calls;
    return NULL;
}

static void formatting(void)
{
    char bytes[128];
    const char *expected = "native -9223372036854775808 18446744073709551615 0000cafe";
    int count = erts_print(ERTS_PRINT_SBUF, bytes, "%s %lld %llu %08x", "native",
                           (long long)INT64_MIN, (unsigned long long)UINT64_MAX, 0xcafe);
    assert(count == (int)strlen(expected) && !strcmp(bytes, expected));
    erts_print_sn_buf small = {.buf = bytes, .size = 4};
    assert(erts_print(ERTS_PRINT_SNBUF, &small, "%s", "abcdef") == 6 && !strcmp(bytes, "abc"));
    struct sink sink = {0};
    assert(erts_print(collect, &sink, "%s:%d", "native", 42) == 9);
    assert(sink.length == 9 && !strcmp(sink.bytes, "native:42") && sink.calls > 0);
    sink = (struct sink){.reject = 1};
    assert(erts_print(collect, &sink, "%s", "rejected") == -EIO);
    assert(sink.calls == 1 && sink.length == 1 && sink.bytes[0] == 'r');
    erts_dsprintf_buf_t dynamic = {.str = bytes, .str_len = 0, .size = sizeof(bytes), .grow = reject_growth};
    assert(erts_print(ERTS_PRINT_DSBUF, &dynamic, "%s", "fixed") == 5);
    assert(dynamic.str == bytes && dynamic.str_len == 5 && !strcmp(bytes, "fixed"));
    dynamic.size = 6; grow_calls = 0;
    assert(erts_print(ERTS_PRINT_DSBUF, &dynamic, "%s", "more") == -ENOMEM && grow_calls == 1);
    assert(dynamic.str == bytes && dynamic.str_len == 5 && bytes[0] == 0);
    /* Invalid descriptor arguments are not dereferenced or formatted. */
    errno = 0;
    assert(erts_print(ERTS_PRINT_FD, (void *)(SWord)-1, "%s", (char *)NULL) == -ENOTSUP);
    assert(errno == ENOTSUP);
    assert(erts_print(ERTS_PRINT_STDOUT, NULL, "ERTS UTILS stdout %d\n", 42) == 21);
    assert(erts_print(ERTS_PRINT_STDERR, NULL, "ERTS UTILS stderr %d\n", 42) == 21);
    assert(erts_print(ERTS_PRINT_FILE, stdout, "ERTS UTILS file %d\n", 42) == 19);
}

static void terms(void)
{
    Uint size = 0;
    assert(erts_bld_uint(NULL, &size, ~(Uint)0) == THE_NON_VALUE);
    assert(erts_bld_sint64(NULL, &size, INT64_MIN) == THE_NON_VALUE);
    assert(erts_bld_uint(NULL, &size, MAX_SMALL) == THE_NON_VALUE);
    assert(erts_bld_sint64(NULL, &size, MIN_SMALL) == THE_NON_VALUE);
    assert(erts_bld_cons(NULL, &size, NIL, NIL) == THE_NON_VALUE);
    assert(erts_bld_string_n(NULL, &size, NULL, 6) == THE_NON_VALUE);
    assert(erts_bld_list(NULL, &size, 3, NULL) == THE_NON_VALUE);
    assert(size > 0 && size < 128);
    /* The C allocation owns all backing. Terms borrow it only inside this
     * scope; no term survives free and no VM heap/GC is synthesized. */
    Uint *base = malloc((size+2)*sizeof(*base));
    assert(base);
    base[0] = 0x12345678; base[size+1] = 0xabcdef01;
    Uint *hp = base+1;
    Eterm large = erts_bld_uint(&hp, NULL, ~(Uint)0);
    assert(is_big(large) && !big_sign(large) && BIG_DIGIT(big_val(large), 0) == ~(Uint)0);
    Eterm negative = erts_bld_sint64(&hp, NULL, INT64_MIN);
    assert(is_big(negative) && big_sign(negative) && BIG_DIGIT(big_val(negative), 0) == ((Uint)1 << 63));
    Eterm small = erts_bld_uint(&hp, NULL, MAX_SMALL);
    assert(is_small(small) && signed_val(small) == MAX_SMALL);
    small = erts_bld_sint64(&hp, NULL, MIN_SMALL);
    assert(is_small(small) && signed_val(small) == MIN_SMALL);
    Eterm cons = erts_bld_cons(&hp, NULL, large, NIL);
    assert(CAR(list_val(cons)) == large && CDR(list_val(cons)) == NIL && is_string(cons) == 0);
    Eterm string = erts_bld_string_n(&hp, NULL, "native", 6);
    assert(is_string(string) == 6);
    for (unsigned i = 0; i < 6; ++i) {
        assert(is_list(string) && unsigned_val(CAR(list_val(string))) == (unsigned char)"native"[i]);
        string = CDR(list_val(string));
    }
    assert(is_nil(string));
    Eterm values[] = {make_small(0), make_small(255), make_small(256)};
    Eterm list = erts_bld_list(&hp, NULL, 3, values);
    assert(is_string(list) == 0);
    for (unsigned i = 0; i < 3; ++i) {
        assert(CAR(list_val(list)) == values[i]); list = CDR(list_val(list));
    }
    assert(is_nil(list) && is_string(NIL) == 0);
    assert(erts_bld_string_n(&hp, NULL, NULL, 0) == NIL);
    assert(erts_bld_list(&hp, NULL, 0, NULL) == NIL);
    assert(hp == base+1+size && base[0] == 0x12345678 && base[size+1] == 0xabcdef01);
    free(base);
}

static void exercise(void)
{
    uint64_t baseline = blocks();
    formatting(); terms();
    volatile double values[] = {0.0, -0.0, DBL_MAX, -DBL_MAX, DBL_MIN, 0x1p-1074, INFINITY, -INFINITY, NAN};
    for (unsigned i = 0; i < sizeof(values)/sizeof(values[0]); ++i)
        assert(!!erts_isfinite(values[i]) == (i < 6));
    SysAllocStat stats;
    assert(sys_alloc_opt(-1, 1) == 0 && sys_alloc_opt(0, 0) == 0);
    sys_alloc_stat(&stats);
    assert(stats.trim_threshold == -1 && stats.top_pad == -1 && stats.mmap_threshold == -1 && stats.mmap_max == -1);
    assert(blocks() == baseline);
}

static void *worker(void *argument)
{
    exercise();
    *(unsigned *)argument = 42;
    return argument;
}

int main(void)
{
    assert(blocks() == 0);
    erts_init_utils_mem();
    exercise();
    ethr_init_data early = ETHR_INIT_DATA_DEFAULT_INITER;
    assert(ethr_init(&early) == 0);
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads = 1; late.reader_groups = 1;
    assert(ethr_late_init(&late) == 0);
    ethr_tid tid;
    unsigned value = 0;
    assert(ethr_thr_create(&tid, worker, &value, NULL) == 0);
    void *result = NULL;
    assert(ethr_thr_join(tid, &result) == 0 && result == &value && value == 42);
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    assert(blocks() == 0);
    puts("ERTS UTILS common formatting term builders finite classification exact join and zero owners PASS");
    return 0;
}
