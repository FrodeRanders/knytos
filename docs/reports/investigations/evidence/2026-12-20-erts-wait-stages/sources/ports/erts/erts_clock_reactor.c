/* SPDX-License-Identifier: Apache-2.0 */
#include <limits.h>
#include <stdio.h>
#include "erts_system_time.h"
#include "erts_clock_reactor.h"
#ifdef ERTS_KNYTOS_WAIT_DIAGNOSTICS
#include "erts_wait_probe.h"
#endif

#define SECOND_NS UINT64_C(1000000000)
#define PUBLICATION_ATTEMPTS 4
/* Startup/poller is the sole mutator. The existing clock publisher handles
 * concurrent scalar readers; this state never owns an IPC handle or loan. */
static struct {
    uint64_t max_age, interval, next, sequence;
    struct knytos_realtime_sample sample;
    unsigned started, pending, attempts, failed;
#ifdef ERTS_KNYTOS_CLOCK_DIAGNOSTICS
    uint64_t query_ns;
#endif
} refresh;

int knytos_erts_clock_reactor_start(uint64_t max_age_ns, uint64_t interval_ns)
{
    if (!knytos_thread_is_startup() || refresh.started || max_age_ns < 4*SECOND_NS
        || interval_ns < SECOND_NS || interval_ns > max_age_ns/4)
        return KNYTOS_INVALID;
    refresh.max_age = max_age_ns;
    refresh.interval = interval_ns;
    refresh.started = 1;
    return knytos_erts_clock_reactor_step();
}

static int update(void)
{
    uint64_t now;
    int status = knytos_clock_monotonic_ns(&now);
    if (status != KNYTOS_OK) return status;
    if (now < refresh.next) return KNYTOS_OK;
#ifdef ERTS_KNYTOS_CLOCK_DIAGNOSTICS
    uint64_t query_started = now;
    int queried = !refresh.pending;
#endif
    if (!refresh.pending) {
        status = knytos_clock_realtime_sample(&refresh.sample);
        if (status != KNYTOS_OK) return status;
        refresh.pending = 1;
        refresh.attempts = 0;
    }
    status = knytos_clock_monotonic_ns(&now);
    if (status != KNYTOS_OK) return status;
#ifdef ERTS_KNYTOS_CLOCK_DIAGNOSTICS
    if (queried) {
        if (now < query_started) return KNYTOS_INVALID;
        /* Retain this with the prepared sample; a publication retry does not
         * measure a fresh query. Both observations already exist in policy. */
        refresh.query_ns = now-query_started;
    }
#endif
    if (now > UINT64_MAX-refresh.interval || refresh.sequence == UINT64_MAX)
        return KNYTOS_OVERFLOW;
    ++refresh.attempts;
    status = knytos_erts_clock_publish(&refresh.sample,refresh.max_age);
    if (status == KNYTOS_BUSY && refresh.attempts < PUBLICATION_ATTEMPTS) {
        /* Scalar reader pins have no release notification. This bounded policy
         * backoff retains the exact sample, anchor and age limit; no spin or
         * query retry. Expiry is still enforced by every local clock getter. */
        refresh.next = now + refresh.interval/PUBLICATION_ATTEMPTS;
        return KNYTOS_OK;
    }
    if (status != KNYTOS_OK) return status;
    refresh.pending = 0;
    refresh.next = now + refresh.interval;
    ++refresh.sequence;
    char message[160];
#ifdef ERTS_KNYTOS_CLOCK_DIAGNOSTICS
    int length = snprintf(message,sizeof(message),
        "BEAM clock refresh sequence=%llu attempts=%u age_limit_ms=%llu query_ns=%llu",
        (unsigned long long)refresh.sequence,refresh.attempts,
        (unsigned long long)(refresh.max_age/1000000),
        (unsigned long long)refresh.query_ns);
#else
    int length = snprintf(message,sizeof(message),
        "BEAM clock refresh sequence=%llu attempts=%u age_limit_ms=%llu",
        (unsigned long long)refresh.sequence,refresh.attempts,
        (unsigned long long)(refresh.max_age/1000000));
#endif
    uint32_t truncated = 0;
    if (length <= 0 || (size_t)length >= sizeof(message)) return KNYTOS_OVERFLOW;
    status = knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.time",9,
                             message,(size_t)length,&truncated);
#ifdef ERTS_KNYTOS_WAIT_DIAGNOSTICS
    if (status != KNYTOS_OK || truncated) return status != KNYTOS_OK ? status : KNYTOS_OVERFLOW;
    return knytos_erts_wait_probe_report(refresh.sequence);
#else
    return status != KNYTOS_OK ? status : truncated ? KNYTOS_OVERFLOW : KNYTOS_OK;
#endif
}

int knytos_erts_clock_reactor_step(void)
{
    if (!knytos_thread_is_startup() || !refresh.started || refresh.failed)
        return KNYTOS_INVALID;
    int status = update();
    if (status != KNYTOS_OK) refresh.failed = 1;
    return status;
}

int knytos_erts_clock_reactor_timeout(int64_t requested_ms, int64_t *output)
{
    if (!knytos_thread_is_startup() || !refresh.started || requested_ms < -1
        || refresh.failed || !output || (uintptr_t)output % _Alignof(int64_t)) return KNYTOS_INVALID;
    uint64_t now;
    int status = knytos_clock_monotonic_ns(&now);
    if (status != KNYTOS_OK) return status;
    uint64_t remaining = refresh.next > now ? refresh.next-now : 0;
    uint64_t rounded = remaining/1000000 + (remaining%1000000 != 0);
    if (rounded > INT64_MAX) return KNYTOS_OVERFLOW;
    *output = requested_ms >= 0 && requested_ms < (int64_t)rounded
        ? requested_ms : (int64_t)rounded;
    return KNYTOS_OK;
}
