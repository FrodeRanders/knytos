/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "knytos.h"
#include "config.h"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
#include "sys.h"
#include "global.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    return stats.blocks;
}

static void analyze(const byte *bytes, Uint size, int expected, Uint count,
                    Uint consumed, Sint latin1)
{
    const byte *end = NULL;
    Uint chars = ~(Uint)0;
    Sint latin = -2;
    assert(erts_analyze_utf8_x(bytes, size, &end, &chars, NULL, &latin, 0) == expected);
    assert(end == bytes + consumed && chars == count && latin == latin1);
    assert(erts_analyze_utf8(bytes, size, &end, &chars, NULL) == expected);
    assert(end == bytes + consumed && chars == count);
}

static Uint encode(Uint cp, byte bytes[4])
{
    if (cp < 0x80) { bytes[0] = cp; return 1; }
    if (cp < 0x800) {
        bytes[0] = 0xc0 | (cp >> 6); bytes[1] = 0x80 | (cp & 63); return 2;
    }
    if (cp < 0x10000) {
        bytes[0] = 0xe0 | (cp >> 12); bytes[1] = 0x80 | ((cp >> 6) & 63);
        bytes[2] = 0x80 | (cp & 63); return 3;
    }
    bytes[0] = 0xf0 | (cp >> 18); bytes[1] = 0x80 | ((cp >> 12) & 63);
    bytes[2] = 0x80 | ((cp >> 6) & 63); bytes[3] = 0x80 | (cp & 63); return 4;
}

static void scalars(void)
{
    byte bytes[4];
    /* Every Unicode scalar, including noncharacters, plus every surrogate's
     * prohibited three-byte encoding. This is not a locale-dependent oracle. */
    for (Uint cp = 0; cp <= 0x10ffff; ++cp) {
        Uint size = encode(cp, bytes);
        if (cp >= 0xd800 && cp <= 0xdfff)
            analyze(bytes, size, ERTS_UTF8_ERROR, 0, 0, 0);
        else
            analyze(bytes, size, ERTS_UTF8_OK, 1, size, cp <= 255 ? 1 : -1);
    }
}

static void malformed(void)
{
    const byte empty[] = {0xff};
    analyze(empty, 0, ERTS_UTF8_OK, 0, 0, 0);
    for (Uint lead = 0x80; lead <= 0xff; ++lead) {
        byte lone[] = {lead};
        analyze(lone, 1, lead >= 0xc0 && lead <= 0xf7 ? ERTS_UTF8_INCOMPLETE : ERTS_UTF8_ERROR,
                0, 0, 0);
    }
    const byte examples[][4] = {
        {0xc2, 0xa3}, {0xe2, 0x82, 0xac}, {0xf0, 0x90, 0x8d, 0x88}
    };
    for (Uint n = 0; n < 3; ++n)
        for (Uint prefix = 1; prefix < n + 2; ++prefix)
            analyze(examples[n], prefix, ERTS_UTF8_INCOMPLETE, 0, 0, 0);
    const byte bad[][4] = {
        {0x80}, {0xbf}, {0xc0, 0x80}, {0xc1, 0xbf}, {0xc2, 0x41},
        {0xe0, 0x9f, 0xbf}, {0xed, 0xa0, 0x80}, {0xe2, 0x41, 0xac},
        {0xe2, 0x82, 0x41}, {0xf0, 0x8f, 0xbf, 0xbf},
        {0xf4, 0x90, 0x80, 0x80}, {0xf5, 0x80, 0x80, 0x80},
        {0xf0, 0x41, 0x80, 0x80}, {0xf0, 0x90, 0x41, 0x80},
        {0xf0, 0x90, 0x80, 0x41}, {0xf8}, {0xff}
    };
    const Uint lengths[] = {1,1,2,2,2,3,3,3,3,4,4,4,4,4,4,1,1};
    _Static_assert(sizeof(lengths)/sizeof(lengths[0]) == sizeof(bad)/sizeof(bad[0]), "bad vectors");
    for (Uint n = 0; n < sizeof(lengths)/sizeof(lengths[0]); ++n) {
        analyze(bad[n], lengths[n], ERTS_UTF8_ERROR, 0, 0, 0);
        byte prefixed[5] = {'A'};
        sys_memcpy(prefixed+1, bad[n], lengths[n]);
        analyze(prefixed, lengths[n]+1, ERTS_UTF8_ERROR, 1, 1, 1);
    }
}

static void limits(void)
{
    const byte mixed[] = {'A', 0xc2, 0xa3, 0xe2, 0x82, 0xac, 0xf0, 0x90, 0x8d, 0x88};
    analyze(mixed, sizeof(mixed), ERTS_UTF8_OK, 4, sizeof(mixed), -1);
    const Uint offsets[] = {0,1,3,6,10};
    for (Uint max = 1; max <= 5; ++max) {
        const byte *end;
        Uint chars;
        Sint latin;
        assert(erts_analyze_utf8_x(mixed, sizeof(mixed), &end, &chars, NULL, &latin, max) ==
               (max < 4 ? ERTS_UTF8_OK_MAX_CHARS : ERTS_UTF8_OK));
        Uint count = max < 4 ? max : 4;
        assert(chars == count && end == mixed+offsets[count]);
        assert(latin == (count <= 2 ? (Sint)count : -1));
    }
    /* Resume solely from the returned byte position, with a fresh budget for
     * each invocation. No bytes from an accepted prefix are replayed. */
    const byte *cursor = mixed;
    Uint total = 0;
    for (Uint n = 0; n < 4; ++n) {
        const byte *end;
        Uint chars;
        int left = 1;
        assert(erts_analyze_utf8(cursor, mixed+sizeof(mixed)-cursor, &end, &chars, &left) ==
               (n == 3 ? ERTS_UTF8_OK : ERTS_UTF8_ANALYZE_MORE));
        assert(chars == 1 && end == mixed+offsets[n+1] && left == 0);
        total += chars; cursor = end;
    }
    assert(total == 4 && cursor == mixed+sizeof(mixed));
    const byte *bounded_end;
    Uint bounded_chars;
    Sint bounded_latin;
    int budget = 1;
    assert(erts_analyze_utf8_x(mixed, sizeof(mixed), &bounded_end, &bounded_chars,
                             &budget, &bounded_latin, 1) == ERTS_UTF8_OK_MAX_CHARS);
    assert(bounded_end == mixed+1 && bounded_chars == 1 && bounded_latin == 1 && budget == 1);
    byte ascii[256];
    sys_memset(ascii, 'a', sizeof(ascii));
    const byte *end;
    Uint chars;
    Sint latin;
    assert(erts_analyze_utf8_x(ascii, sizeof(ascii), &end, &chars, NULL, &latin, 255) == ERTS_UTF8_OK_MAX_CHARS);
    assert(chars == 255 && latin == 255 && end == ascii+255);
    assert(erts_analyze_utf8_x(ascii, 255, &end, &chars, NULL, &latin, 255) == ERTS_UTF8_OK);
    assert(chars == 255 && latin == 255 && end == ascii+255);

    /* The list constructor requires valid nonempty UTF-8 and enough caller
     * words. Only analyzed buffers reach it; no process heap is synthesized. */
    for (Uint count = 1; count <= 4; ++count) {
        Eterm words[10];
        for (Uint n = 0; n < 10; ++n) words[n] = make_small(-123);
        Eterm *hp = words+1;
        Uint built, eaten;
        Eterm tail = make_small(42);
        Eterm list = erts_make_list_from_utf8_buf(&hp, count, mixed, sizeof(mixed), &built, &eaten, tail);
        assert(built == count && eaten == sizeof(mixed)-offsets[4-count]);
        assert(hp == words+1+2*count && words[0] == make_small(-123) && *hp == make_small(-123));
        const Uint points[] = {'A', 0xa3, 0x20ac, 0x10348};
        for (Uint n = 4-count; n < 4; ++n) {
            assert(is_list(list));
            Eterm *cell = list_val(list);
            assert(CAR(cell) == make_small(points[n]));
            list = CDR(cell);
        }
        assert(list == tail);
    }
}

static void exercise(void)
{
    uint64_t before = blocks();
    scalars(); malformed(); limits();
    assert(blocks() == before);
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
    exercise();
    ethr_init_data early = ETHR_INIT_DATA_DEFAULT_INITER;
    assert(ethr_init(&early) == 0);
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads = 1; late.reader_groups = 1;
    assert(ethr_late_init(&late) == 0);
    unsigned value = 0;
    ethr_tid tid;
    assert(ethr_thr_create(&tid, worker, &value, NULL) == 0);
    void *result = NULL;
    assert(ethr_thr_join(tid, &result) == 0 && result == &value && value == 42);
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    assert(blocks() == 0);
    puts("ERTS UNICODE common scalar validation resumable analysis caller-owned lists worker exact join and zero heap owners PASS");
    return 0;
}
