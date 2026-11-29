/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <inttypes.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "erl_printf_format.h"

_Static_assert(sizeof(int) == SIZEOF_INT && sizeof(long) == SIZEOF_LONG
               && sizeof(long long) == SIZEOF_LONG_LONG
               && sizeof(void *) == SIZEOF_VOID_P, "Host must match configured integer widths");

struct output { char bytes[128]; size_t length; };
static int collect(void *argument, char *bytes, size_t length)
{
    struct output *out = argument;
    assert(length < sizeof(out->bytes)-out->length);
    memcpy(out->bytes+out->length, bytes, length); out->length += length;
    out->bytes[out->length] = 0;
    return (int)length;
}
static void check(char *format, ...)
{
    struct output out = {0};
    char expected[128];
    va_list args, standard;
    va_start(args, format); va_copy(standard, args);
    int count = vsnprintf(expected, sizeof(expected), format, standard);
    va_end(standard);
    assert(count >= 0 && count < (int)sizeof(expected));
    assert(erts_printf_format(collect, &out, format, args) == count);
    va_end(args);
    assert(out.length == (size_t)count && !strcmp(out.bytes, expected));
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    int mode = atoi(argv[1]);
    if (mode == 0) {
        volatile int values[] = {INT_MIN, INT_MIN+1, -1, 0, 1, INT_MAX};
        for (unsigned n = 0; n < sizeof(values)/sizeof(values[0]); ++n) {
            check("errno_%d", values[n]); check("%+025i", values[n]);
        }
    } else if (mode == 1) {
        volatile long values[] = {LONG_MIN, LONG_MIN+1, -1, 0, 1, LONG_MAX};
        for (unsigned n = 0; n < sizeof(values)/sizeof(values[0]); ++n) check("%ld", values[n]);
    } else if (mode == 2) {
        volatile long long values[] = {LLONG_MIN, LLONG_MIN+1, -1, 0, 1, LLONG_MAX};
        for (unsigned n = 0; n < sizeof(values)/sizeof(values[0]); ++n) check("%lld", values[n]);
    } else if (mode == 3 || mode == 4) {
        volatile int64_t values[] = {INT64_MIN, INT64_MIN+1, -1, 0, 1, INT64_MAX};
        for (unsigned n = 0; n < sizeof(values)/sizeof(values[0]); ++n) {
            struct output out = {0}; char expected[128];
            int count = snprintf(expected, sizeof(expected), "%" PRId64, values[n]);
            int result = mode == 3 ? erts_printf_sword(collect, &out, 'd', 0, 0, (ErlPfSWord)values[n]) :
                                    erts_printf_sword64(collect, &out, 'd', 0, 0, (ErlPfSWord64)values[n]);
            assert(result == count && !strcmp(out.bytes, expected));
        }
    } else if (mode == 5 || mode == 6) {
        volatile int values[] = {mode == 5 ? SCHAR_MIN : SHRT_MIN, -1, 0, 1,
                                 mode == 5 ? SCHAR_MAX : SHRT_MAX};
        for (unsigned n = 0; n < sizeof(values)/sizeof(values[0]); ++n)
            check(mode == 5 ? "%hhd" : "%hd", values[n]);
    } else assert(0);
    printf("format signed limits mode=%d PASS\n", mode);
    return 0;
}
