/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_SLEEP_H
#define KNYTOS_ERTS_SLEEP_H
#include <stdint.h>
#include <stdlib.h>
#include "knytos.h"

#ifndef KNYTOS_NATIVE_WORKERS
#error "Native ERTS sleep requires participant private completion queues"
#endif

static _Noreturn void knytos_erts_sleep_failed(void)
{
    static const char message[] = "[erts] native sleep failed\n";
    /* No formatting, finalizers or cleanup beneath an unknown ERTS lock.
     * Rejected waiting cannot be retried as if time had elapsed. */
    (void)knytos_console_write(message, sizeof(message) - 1);
    abort();
}

static int knytos_erts_milli_sleep(long ms)
{
    uint64_t now, deadline;
    if (ms <= 0) return 0;
    if (knytos_clock_monotonic_ns(&now) != KNYTOS_OK
        || (uint64_t)ms > (UINT64_MAX - now) / UINT64_C(1000000))
        knytos_erts_sleep_failed();
    deadline = now + (uint64_t)ms * UINT64_C(1000000);
    while (now < deadline) {
        uint64_t remaining = deadline - now;
        uint64_t rounded_ms = remaining / UINT64_C(1000000)
            + (remaining % UINT64_C(1000000) != 0);
        uint32_t chunk = rounded_ms > UINT32_MAX ? UINT32_MAX : (uint32_t)rounded_ms;
        int status = knytos_thread_wait(chunk);
        uint64_t observed;
        if (status != KNYTOS_OK && status != KNYTOS_DEADLINE)
            knytos_erts_sleep_failed();
        if (knytos_clock_monotonic_ns(&observed) != KNYTOS_OK || observed < now)
            knytos_erts_sleep_failed();
        now = observed;
    }
    return 0;
}
#endif
