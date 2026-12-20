/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "qemu/osdep.h"
#include "qemu/atomic.h"
#include "qemu/timer.h"
#include "system/knytos-timer-context.h"
#include "system/knytos-timer-probe.h"
#include "trace.h"

static __thread struct kp_context local;
static uint64_t next_epoch = 1;
static bool terminal;

void knytos_probe_poll_begin(int64_t requested)
{
    int saved = errno;
    if (trace_event_get_state(TRACE_KNYTOS_MAIN_POLL) &&
        trace_event_get_state(TRACE_KNYTOS_VTIMER_EXPIRY) &&
        !qatomic_read(&terminal)) {
        uint64_t epoch = qatomic_fetch_inc(&next_epoch);
        if (!epoch) {
            qatomic_set(&terminal, true);
        }
        int64_t v = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        int64_t m = qemu_clock_get_ns(QEMU_CLOCK_REALTIME);
        kp_begin(&local, epoch, requested, qemu_timeout_ns_to_ms(requested),
                 v, m);
    } else {
        local.active = false;
    }
    errno = saved;
}

void knytos_probe_poll_return(int result)
{
    int saved = errno;
    if (local.active) {
        int64_t v = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        int64_t m = qemu_clock_get_ns(QEMU_CLOCK_REALTIME);
        kp_return(&local, result, saved, v, m);
    }
    errno = saved;
}

void knytos_probe_timers_begin(void)
{
    int saved = errno;
    if (local.active) {
        int64_t v = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        int64_t m = qemu_clock_get_ns(QEMU_CLOCK_REALTIME);
        kp_run(&local, v, m);
    }
    errno = saved;
}

void knytos_probe_vtimer(uint32_t cpu, uint64_t cval, uint64_t offset,
                        uint64_t period)
{
    int saved = errno;
    if (trace_event_get_state(TRACE_KNYTOS_VTIMER_EXPIRY)) {
        int64_t v = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        int64_t m = qemu_clock_get_ns(QEMU_CLOCK_REALTIME);
        if (!kp_capture(&local, cpu, cval, offset, period, v, m)) {
            trace_knytos_vtimer_expiry(0, cpu, cval, offset, period, v, m,
                                      -1, -1, KP_UNMATCHED);
        }
    }
    errno = saved;
}

void knytos_probe_finish(void)
{
    int saved = errno;
    if (local.active) {
        /* Samples are complete before formatting; no CPU/timer borrow survives
         * the callback. Disable this context before any diagnostic publication. */
        local.active = false;
        trace_knytos_main_poll(local.epoch, local.requested, local.rounded_ms,
            local.begin_v, local.end_v, local.begin_m, local.end_m,
            local.result, local.error, local.flags | (local.count << 16));
        for (unsigned i = 0; i < local.count; ++i) {
            const struct kp_expiry *s = &local.expiries[i];
            trace_knytos_vtimer_expiry(local.epoch, s->cpu, s->cval, s->offset,
                s->period, s->virtual_ns, s->monotonic_ns, local.run_v,
                local.run_m, local.flags | (i << 8));
        }
    }
    errno = saved;
}
