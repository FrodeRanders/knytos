/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _DARWIN_C_SOURCE 1
#include <assert.h>
#include <errno.h>
#include <glib.h>
#include <inttypes.h>
#include <mach/mach_time.h>
#include <pthread.h>
#include <pthread/qos.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/event.h>
#include <time.h>
#include <unistd.h>

enum { ROUNDS = 400, PER_ROUND = 12 };
enum backend { DEFAULT_TIMER, CRITICAL_TIMER, GLIB_WAIT };
static const char *names[] = { "default", "critical", "glib" };
static const uint64_t durations[] = { 500000, 1000000, 1500000, 2000000 };
static mach_timebase_info_data_t timebase;

/* One complete owner, retained across interruption and cancellation receipts.
 * Timing contexts borrow this hosted owner; no guest capability is involved. */
struct context {
    int pipe[2], queue;
    uint64_t epoch, deadline;
    bool armed;
};
struct result {
    int count, error, timer, readable;
    struct kevent64_s event;
};
struct sample {
    enum backend backend;
    unsigned round, flags;
    uint64_t request, begin, end, target, epoch;
    int64_t cb, mb, me, ce;
    struct result result;
};
static struct sample samples[ROUNDS * PER_ROUND];
static const char *controls[16];
static unsigned control_count;
static volatile sig_atomic_t signals_seen;

static int64_t ns(clockid_t clock)
{
    struct timespec t;
    assert(!clock_gettime(clock, &t));
    return (int64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}
static uint64_t interval(uint64_t request)
{
    assert(request <= 100000000 && timebase.numer && timebase.denom);
    return (request * timebase.denom + timebase.numer - 1) / timebase.numer;
}
static unsigned flags(enum backend backend)
{
    return NOTE_MACHTIME | NOTE_ABSOLUTE |
           (backend == CRITICAL_TIMER ? NOTE_CRITICAL : 0);
}
static void passed(const char *name)
{
    assert(control_count < sizeof(controls)/sizeof(controls[0]));
    controls[control_count++] = name;
}
static void receipt(struct context *c, uint64_t ident, int16_t filter,
                    uint16_t operation, uint64_t epoch, bool missing)
{
    struct kevent64_s change, event;
    EV_SET64(&change, ident, filter, operation | EV_RECEIPT, 0, 0, epoch, 0, 0);
    int n = kevent64(c->queue, &change, 1, &event, 1, 0, NULL);
    assert(n == 1 && event.ident == ident && event.filter == filter);
    assert((event.flags & EV_ERROR) && event.udata == epoch);
    assert(event.data == 0 || (missing && event.data == ENOENT));
}
static void prepare(struct context *c)
{
    *c = (struct context) { .queue = -1 };
    assert(!pipe(c->pipe));
    c->queue = kqueue();
    assert(c->queue >= 0);
    receipt(c, (uint64_t)c->pipe[0], EVFILT_READ, EV_ADD | EV_CLEAR, 0, false);
}
static void cancel(struct context *c)
{
    assert(c->armed);
    /* ENOENT is an explicit absence receipt in our exclusively owned queue,
     * including an interrupted submission that may not have installed a timer. */
    receipt(c, 1, EVFILT_TIMER, EV_DELETE, c->epoch, true);
    c->armed = false;
}
static struct result receive(struct context *c, enum backend backend, bool start)
{
    struct kevent64_s change, events[2];
    if (start) {
        assert(!c->armed && c->epoch != UINT64_MAX);
        ++c->epoch;
        c->armed = true; /* retain uncertain submission through an error/EINTR */
        EV_SET64(&change, 1, EVFILT_TIMER, EV_ADD | EV_ENABLE | EV_ONESHOT,
                 flags(backend), (int64_t)c->deadline, c->epoch, 0, 0);
    } else {
        assert(c->armed);
    }
    struct result r = {0};
    r.count = kevent64(c->queue, start ? &change : NULL, start ? 1 : 0,
                       events, 2, 0, NULL);
    r.error = r.count < 0 ? errno : 0;
    for (int i = 0; i < r.count; ++i) {
        struct kevent64_s e = events[i];
        assert(!(e.flags & EV_ERROR));
        if (e.filter == EVFILT_TIMER) {
            assert(c->armed && e.ident == 1 && e.udata == c->epoch && e.data == 1);
            c->armed = false;
            ++r.timer;
            r.event = e;
        } else {
            assert(e.filter == EVFILT_READ && e.ident == (uint64_t)c->pipe[0] && !e.udata);
            assert(e.data > 0);
            ++r.readable;
        }
    }
    return r;
}
static void on_signal(int number) { (void)number; ++signals_seen; }
struct signal_job { pthread_t target; unsigned count; atomic_bool done; };
static void *send_signals(void *opaque)
{
    struct signal_job *job = opaque;
    for (unsigned i = 0; i < job->count && !atomic_load(&job->done); ++i) {
        struct timespec delay = { .tv_nsec = 2000000 };
        assert(!nanosleep(&delay, NULL));
        if (!atomic_load(&job->done)) { assert(!pthread_kill(job->target, SIGUSR1)); }
    }
    return NULL;
}
static void interrupted(struct context *c, enum backend b, bool retry)
{
    struct signal_job job = { .target = pthread_self(), .count = retry ? 3 : 1,
                             .done = ATOMIC_VAR_INIT(false) };
    pthread_t sender;
    signals_seen = 0;
    assert(!pthread_create(&sender, NULL, send_signals, &job));
    c->deadline = mach_absolute_time() + interval(retry ? 20000000 : 100000000);
    const uint64_t original = c->deadline, epoch = c->epoch + 1;
    unsigned interrupts = 0, calls = 0;
    for (;;) {
        assert(++calls <= 8);
        struct result r = receive(c, b, calls == 1);
        assert(c->deadline == original && c->epoch == epoch);
        if (r.count < 0) {
            assert(r.error == EINTR && c->armed);
            ++interrupts;
            if (!retry) { break; }
        } else {
            assert(retry && r.count == 1 && r.timer == 1 && !r.readable && !c->armed);
            assert(mach_absolute_time() >= original);
            break;
        }
    }
    atomic_store(&job.done, true);
    assert(!pthread_join(sender, NULL));
    assert(interrupts && signals_seen);
    if (c->armed) { cancel(c); }
}
static void check_controls(struct context *c)
{
    struct sigaction action = { .sa_handler = on_signal }, previous;
    assert(!sigemptyset(&action.sa_mask) && !sigaction(SIGUSR1, &action, &previous));
    sigset_t signal_set, old_mask;
    assert(!sigemptyset(&signal_set) && !sigaddset(&signal_set, SIGUSR1));
    assert(!pthread_sigmask(SIG_UNBLOCK, &signal_set, &old_mask));
    for (enum backend b = DEFAULT_TIMER; b <= CRITICAL_TIMER; ++b) {
        c->deadline = mach_absolute_time() + interval(200000);
        struct result r = receive(c, b, true);
        assert(r.count == 1 && r.timer == 1 && !r.readable && !c->armed);
        assert(mach_absolute_time() >= c->deadline);
        passed(b == DEFAULT_TIMER ? "default-expiry-identity" : "critical-expiry-identity");
        char byte = 'x';
        assert(write(c->pipe[1], &byte, 1) == 1);
        c->deadline = mach_absolute_time() + interval(100000000);
        r = receive(c, b, true);
        assert(r.readable == 1 && !r.timer && c->armed);
        cancel(c);
        assert(read(c->pipe[0], &byte, 1) == 1);
        /* One bounded stale-event check after confirmed cancellation. */
        struct timespec zero = {0};
        struct kevent64_s event;
        assert(!kevent64(c->queue, NULL, 0, &event, 1, 0, &zero));
        passed(b == DEFAULT_TIMER ? "default-readiness-delete-reuse" : "critical-readiness-delete-reuse");
        interrupted(c, b, false);
        passed(b == DEFAULT_TIMER ? "default-eintr-retains-then-cancels" : "critical-eintr-retains-then-cancels");
        interrupted(c, b, true);
        passed(b == DEFAULT_TIMER ? "default-repeated-eintr-one-deadline" : "critical-repeated-eintr-one-deadline");
    }
    struct kevent64_s change, event;
    EV_SET64(&change, 99, EVFILT_TIMER, EV_DELETE | EV_RECEIPT, 0, 0, 99, 0, 0);
    assert(kevent64(c->queue, &change, 1, &event, 1, 0, NULL) == 1);
    assert(event.ident == 99 && event.udata == 99 && (event.flags & EV_ERROR) && event.data == ENOENT);
    passed("error-receipt-is-not-expiry");
    assert(!pthread_sigmask(SIG_SETMASK, &old_mask, NULL));
    assert(!sigaction(SIGUSR1, &previous, NULL));
    GPollFD p = { .fd = c->pipe[0], .events = G_IO_IN };
    char byte = 'x';
    assert(write(c->pipe[1], &byte, 1) == 1 && g_poll(&p, 1, -1) == 1 && (p.revents & G_IO_IN));
    assert(read(c->pipe[0], &byte, 1) == 1);
    /* Clear the read notification generated by the GLib control. */
    struct timespec zero = {0};
    int count = kevent64(c->queue, NULL, 0, &event, 1, 0, &zero);
    assert(count == 0 || (count == 1 && event.filter == EVFILT_READ));
    passed("glib-retained-descriptor-readiness");
}
static void observe(struct context *c, struct sample *s, enum backend b,
                    unsigned round, uint64_t request)
{
    *s = (struct sample) { .backend = b, .round = round, .request = request,
                          .flags = b == GLIB_WAIT ? 0 : flags(b) };
    s->cb = ns(CLOCK_THREAD_CPUTIME_ID);
    s->mb = ns(CLOCK_MONOTONIC);
    s->begin = mach_absolute_time();
    s->target = s->begin + interval(request);
    if (b == GLIB_WAIT) {
        GPollFD p = { .fd = c->pipe[0], .events = G_IO_IN };
        int result = g_poll(&p, 1, (int)((request + 999999) / 1000000));
        s->result = (struct result) { .count = result, .error = result < 0 ? errno : 0,
                                     .readable = p.revents != 0 };
    } else {
        c->deadline = s->target;
        s->result = receive(c, b, true);
        s->epoch = c->epoch;
        assert(!c->armed); /* stop, retaining the complete context on uncertainty */
    }
    s->end = mach_absolute_time();
    s->me = ns(CLOCK_MONOTONIC);
    s->ce = ns(CLOCK_THREAD_CPUTIME_ID);
}
int main(int argc, char **argv)
{
    bool controls_only = argc == 2 && !strcmp(argv[1], "--controls-only");
    assert(argc == 1 || controls_only);
    assert(mach_timebase_info(&timebase) == KERN_SUCCESS);
    qos_class_t qos_begin, qos_end;
    int priority_begin, priority_end;
    assert(!pthread_get_qos_class_np(pthread_self(), &qos_begin, &priority_begin));
    struct context context;
    prepare(&context);
    check_controls(&context);
    unsigned count = 0;
    if (!controls_only) {
        for (unsigned round = 0; round < ROUNDS; ++round) {
            for (unsigned d = 0; d < 4; ++d) {
                for (unsigned b = 0; b < 3; ++b) {
                    observe(&context, &samples[count++], (round + b) % 3, round,
                            durations[(round + d) % 4]);
                }
            }
        }
    }
    assert(!context.armed);
    assert(!close(context.queue) && !close(context.pipe[0]) && !close(context.pipe[1]));
    assert(!pthread_get_qos_class_np(pthread_self(), &qos_end, &priority_end));
    assert(qos_begin == qos_end && priority_begin == priority_end);
    struct timespec mono, cpu;
    assert(!clock_getres(CLOCK_MONOTONIC, &mono) && !clock_getres(CLOCK_THREAD_CPUTIME_ID, &cpu));
    printf("{\"kind\":\"header\",\"schema\":\"knytos.host-timer-policy.v1\",\"samples\":%u,"
           "\"rounds\":%d,\"timebase_numer\":%u,\"timebase_denom\":%u,\"qos\":%u,\"relative_priority\":%d,"
           "\"glib\":\"%u.%u.%u\",\"monotonic_resolution_ns\":%lld,\"cpu_resolution_ns\":%lld}\n",
           count, controls_only ? 0 : ROUNDS, timebase.numer, timebase.denom, (unsigned)qos_begin,
           priority_begin, glib_major_version, glib_minor_version, glib_micro_version,
           (long long)mono.tv_sec * 1000000000 + mono.tv_nsec,
           (long long)cpu.tv_sec * 1000000000 + cpu.tv_nsec);
    for (unsigned i = 0; i < control_count; ++i) {
        printf("{\"kind\":\"control\",\"name\":\"%s\",\"passed\":true}\n", controls[i]);
    }
    for (unsigned i = 0; i < count; ++i) {
        const struct sample *s = &samples[i];
        const struct kevent64_s *e = &s->result.event;
        printf("{\"kind\":\"sample\",\"index\":%u,\"round\":%u,\"backend\":\"%s\","
               "\"request\":%"PRIu64",\"flags\":%u,\"begin\":%"PRIu64",\"end\":%"PRIu64","
               "\"target\":%"PRIu64",\"epoch\":%"PRIu64",\"cb\":%"PRId64",\"mb\":%"PRId64","
               "\"me\":%"PRId64",\"ce\":%"PRId64",\"count\":%d,\"error\":%d,\"timer\":%d,"
               "\"readable\":%d,\"ident\":%"PRIu64",\"filter\":%d,\"event_flags\":%u,"
               "\"event_fflags\":%u,\"data\":%"PRId64",\"udata\":%"PRIu64"}\n",
               i, s->round, names[s->backend], s->request, s->flags, s->begin, s->end,
               s->target, s->epoch, s->cb, s->mb, s->me, s->ce, s->result.count,
               s->result.error, s->result.timer, s->result.readable, e->ident, e->filter,
               e->flags, e->fflags, e->data, e->udata);
    }
    return 0;
}
