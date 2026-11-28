/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include "knytos_erts_sleep.h"

static unsigned mode, reads, waits, diagnostics;
static uint64_t times[8];
static uint32_t expected_waits[8];
static unsigned expected_reads, expected_count;

int32_t knytos_clock_monotonic_ns(uint64_t *result)
{
    assert(reads < 8);
    if ((mode == 7 && reads == 0) || (mode == 8 && reads == 1)) {
        ++reads;
        return KNYTOS_UNAVAILABLE;
    }
    *result = times[reads++];
    return KNYTOS_OK;
}

int32_t knytos_thread_wait(uint32_t milliseconds)
{
    assert(waits < expected_count && milliseconds == expected_waits[waits]);
    ++waits;
    if (mode == 10 || mode == 13) return KNYTOS_WAIT_REJECTED;
    if (mode == 11) return KNYTOS_SHUTDOWN;
    if (mode == 12) return KNYTOS_INVALID;
    return waits & 1 ? KNYTOS_OK : KNYTOS_DEADLINE;
}

int32_t knytos_console_write(const void *bytes, size_t length)
{
    static const char expected[] = "[erts] native sleep failed\n";
    assert(length == sizeof(expected)-1 && !memcmp(bytes, expected, length));
    ++diagnostics;
    return mode == 13 ? -1 : KNYTOS_OK;
}

_Noreturn void abort(void)
{
    assert(mode >= 6 && diagnostics == 1 && reads == expected_reads && waits == expected_count);
    puts("ERTS SLEEP terminal error preserves wait count PASS");
    _Exit(42);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    mode = (unsigned)strtoul(argv[1], NULL, 10);
    long duration = 1;
    times[0] = 100;
    times[1] = 1000100;
    expected_reads = 2;
    expected_count = 1;
    expected_waits[0] = 1;
    switch (mode) {
    case 0: duration = 0; expected_reads = expected_count = 0; break;
    case 1: duration = LONG_MIN; expected_reads = expected_count = 0; break;
    case 2: break;
    case 3:
        times[1] = 250100; times[2] = 750100; times[3] = 1000100;
        expected_waits[1] = expected_waits[2] = 1;
        expected_reads = 4; expected_count = 3; break;
    case 4:
        duration = (long)UINT32_MAX + 2;
        times[1] = times[0] + (uint64_t)UINT32_MAX * 1000000;
        times[2] = times[1] + 2000000;
        expected_waits[0] = UINT32_MAX; expected_waits[1] = 2;
        expected_reads = 3; expected_count = 2; break;
    case 5:
        times[0] = UINT64_MAX - 1000000; times[1] = UINT64_MAX; break;
    case 6: duration = LONG_MAX; expected_reads = 1; expected_count = 0; break;
    case 7: expected_reads = 1; expected_count = 0; break;
    case 8: break;
    case 9: times[1] = 99; break;
    case 10: case 11: case 12: case 13: expected_reads = 1; break;
    case 14:
        times[0] = UINT64_MAX - 999999; expected_reads = 1; expected_count = 0; break;
    default: return 1;
    }
    assert(knytos_erts_milli_sleep(duration) == 0 && mode < 6);
    assert(reads == expected_reads && waits == expected_count && diagnostics == 0);
    puts("ERTS SLEEP monotonic deadline rounding chunks and no-op PASS");
    return 0;
}
