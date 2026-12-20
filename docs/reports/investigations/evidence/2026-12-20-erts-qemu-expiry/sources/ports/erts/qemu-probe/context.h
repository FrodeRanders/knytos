/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef KNYTOS_QEMU_TIMER_CONTEXT_H
#define KNYTOS_QEMU_TIMER_CONTEXT_H
#include <stdbool.h>
#include <stdint.h>

#define KP_CAPACITY 16
#define KP_INVALID 1u
#define KP_OVERFLOW 2u
#define KP_UNMATCHED 4u

/* Timing data only. No descriptor, CPU object or timer owner is retained. */
struct kp_expiry {
    uint32_t cpu;
    uint64_t cval, offset, period;
    int64_t virtual_ns, monotonic_ns;
};
struct kp_context {
    bool active, returned, running;
    uint64_t epoch;
    int64_t requested, begin_v, end_v, begin_m, end_m, run_v, run_m;
    int rounded_ms, result, error;
    unsigned flags, count;
    struct kp_expiry expiries[KP_CAPACITY];
};

static inline void kp_begin(struct kp_context *c, uint64_t epoch,
                            int64_t requested, int rounded_ms,
                            int64_t virtual_ns, int64_t monotonic_ns)
{
    c->active = epoch != 0;
    c->returned = c->running = false;
    c->epoch = epoch;
    c->requested = requested;
    c->rounded_ms = rounded_ms;
    c->begin_v = virtual_ns;
    c->begin_m = monotonic_ns;
    c->end_v = c->end_m = c->run_v = c->run_m = -1;
    c->result = c->error = 0;
    c->count = 0;
    c->flags = epoch ? 0 : KP_INVALID;
}

static inline void kp_return(struct kp_context *c, int result, int error,
                             int64_t virtual_ns, int64_t monotonic_ns)
{
    if (!c->active) {
        return;
    }
    if (c->returned || virtual_ns < c->begin_v || monotonic_ns < c->begin_m) {
        c->flags |= KP_INVALID;
    }
    c->returned = true;
    c->result = result;
    c->error = result < 0 ? error : 0;
    c->end_v = virtual_ns;
    c->end_m = monotonic_ns;
}

static inline void kp_run(struct kp_context *c, int64_t virtual_ns,
                          int64_t monotonic_ns)
{
    if (!c->active) {
        return;
    }
    if (!c->returned || c->running || virtual_ns < c->end_v ||
        monotonic_ns < c->end_m) {
        c->flags |= KP_INVALID;
    }
    c->running = true;
    c->run_v = virtual_ns;
    c->run_m = monotonic_ns;
}

static inline bool kp_capture(struct kp_context *c, uint32_t cpu, uint64_t cval,
                              uint64_t offset, uint64_t period,
                              int64_t virtual_ns, int64_t monotonic_ns)
{
    if (!c->active || !c->returned || !c->running) {
        return false;
    }
    if (!period || virtual_ns < c->run_v || monotonic_ns < c->run_m) {
        c->flags |= KP_INVALID;
    }
    if (c->count == KP_CAPACITY) {
        c->flags |= KP_OVERFLOW;
        return true;
    }
    c->expiries[c->count++] = (struct kp_expiry) {
        .cpu = cpu, .cval = cval, .offset = offset, .period = period,
        .virtual_ns = virtual_ns, .monotonic_ns = monotonic_ns,
    };
    return true;
}
#endif
