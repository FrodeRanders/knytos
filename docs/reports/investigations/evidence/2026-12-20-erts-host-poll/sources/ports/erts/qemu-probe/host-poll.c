/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Standalone Darwin diagnostic; no QEMU or guest timing policy is changed. */
#define _DARWIN_C_SOURCE 1
#include <assert.h>
#include <errno.h>
#include <glib.h>
#include <inttypes.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/select.h>
#include <time.h>
#include <unistd.h>

enum { ROUNDS = 600, BACKENDS = 3, PER_ROUND = 8 };
enum backend { GLIB_WAIT, SELECT_WAIT, POLL_WAIT, CLOCK_ONLY, CPU_LOOP };
static const char *names[] = { "glib", "select", "poll", "clock", "cpu" };
static volatile uint64_t sink;
static volatile sig_atomic_t signals_seen;

struct sample {
    enum backend backend;
    int round, ms, result, error, revents;
    int64_t cb, mb, rb, re, me, ce;
};
static struct sample samples[ROUNDS * PER_ROUND];
struct control { enum backend backend; const char *name; };
static struct control controls[32];
static unsigned control_count;

static int64_t ns(clockid_t clock)
{
    struct timespec t;
    assert(!clock_gettime(clock, &t));
    return (int64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

/* All calls borrow the one pipe read descriptor retained by main. */
static int wait_once(enum backend backend, int fd, int ms, int *revents)
{
    *revents = 0;
    switch (backend) {
    case GLIB_WAIT: {
        GPollFD p = { .fd = fd, .events = G_IO_IN };
        int result = g_poll(&p, 1, ms);
        *revents = p.revents;
        return result;
    }
    case SELECT_WAIT: {
        fd_set read_set;
        FD_ZERO(&read_set);
        assert(fd < FD_SETSIZE);
        if (fd >= 0) {
            FD_SET(fd, &read_set);
        }
        struct timeval timeout = { .tv_sec = ms / 1000,
                                   .tv_usec = (ms % 1000) * 1000 };
        int result = select(fd < 0 ? 0 : fd + 1, &read_set, NULL, NULL,
                            ms < 0 ? NULL : &timeout);
        if (result > 0 && fd >= 0 && FD_ISSET(fd, &read_set)) {
            *revents = POLLIN;
        }
        return result;
    }
    case POLL_WAIT: {
        struct pollfd p = { .fd = fd, .events = POLLIN };
        int result = poll(&p, 1, ms);
        *revents = p.revents;
        return result;
    }
    case CLOCK_ONLY:
        __asm__ volatile("" ::: "memory");
        return 0;
    case CPU_LOOP:
        for (unsigned i = 0; i < 100000; ++i) {
            sink += i;
        }
        return 0;
    }
    assert(false);
}

static void observe(struct sample *s, enum backend backend, int round,
                    int fd, int ms)
{
    *s = (struct sample) { .backend = backend, .round = round, .ms = ms };
    s->cb = ns(CLOCK_THREAD_CPUTIME_ID);
    s->mb = ns(CLOCK_MONOTONIC);
    s->rb = ns(CLOCK_MONOTONIC_RAW);
    errno = 0;
    s->result = wait_once(backend, fd, ms, &s->revents);
    s->error = s->result < 0 ? errno : 0;
    s->re = ns(CLOCK_MONOTONIC_RAW);
    s->me = ns(CLOCK_MONOTONIC);
    s->ce = ns(CLOCK_THREAD_CPUTIME_ID);
    assert(s->cb <= s->ce && s->mb <= s->me && s->rb <= s->re);
}

static void passed(enum backend backend, const char *name)
{
    assert(control_count < sizeof(controls) / sizeof(controls[0]));
    controls[control_count++] = (struct control) { backend, name };
}

static void on_signal(int number)
{
    (void)number;
    ++signals_seen;
}

struct signal_job {
    pthread_t target;
    unsigned count;
    atomic_bool done;
};

static void *send_signals(void *opaque)
{
    struct signal_job *job = opaque;
    for (unsigned i = 0; i < job->count && !atomic_load(&job->done); ++i) {
        struct timespec delay = { .tv_nsec = 2000000 };
        assert(!nanosleep(&delay, NULL));
        if (!atomic_load(&job->done)) {
            assert(!pthread_kill(job->target, SIGUSR1));
        }
    }
    return NULL;
}

static void signal_control(enum backend backend, int fd, bool retry)
{
    struct signal_job job = { .target = pthread_self(), .count = retry ? 3 : 1,
                             .done = ATOMIC_VAR_INIT(false) };
    pthread_t sender;
    signals_seen = 0;
    assert(!pthread_create(&sender, NULL, send_signals, &job));
    /* One unchanged deadline across all interrupted calls in this control. */
    const int64_t deadline = ns(CLOCK_MONOTONIC) + (retry ? 20000000 : 100000000);
    unsigned interrupted = 0, calls = 0;
    for (;;) {
        int64_t remaining = deadline - ns(CLOCK_MONOTONIC);
        if (remaining <= 0) {
            break;
        }
        assert(++calls <= 8);
        int events;
        int result = wait_once(backend, fd, (int)((remaining + 999999) / 1000000), &events);
        int error = errno;
        if (result < 0) {
            assert(error == EINTR);
            ++interrupted;
            if (!retry) {
                break;
            }
        } else {
            assert(retry && !result && ns(CLOCK_MONOTONIC) >= deadline);
            break;
        }
    }
    atomic_store(&job.done, true);
    assert(!pthread_join(sender, NULL));
    assert(interrupted && signals_seen);
    passed(backend, retry ? "eintr-retains-absolute-deadline" : "eintr-is-not-timeout");
}

static void check_controls(int read_fd, int write_fd)
{
    struct sigaction action = { .sa_handler = on_signal }, previous;
    assert(!sigemptyset(&action.sa_mask));
    assert(!sigaction(SIGUSR1, &action, &previous));
    sigset_t one, old_mask;
    assert(!sigemptyset(&one) && !sigaddset(&one, SIGUSR1));
    assert(!pthread_sigmask(SIG_UNBLOCK, &one, &old_mask));
    for (enum backend b = GLIB_WAIT; b <= POLL_WAIT; ++b) {
        char byte = 'x';
        assert(write(write_fd, &byte, 1) == 1);
        int events;
        assert(wait_once(b, read_fd, -1, &events) == 1 && (events & POLLIN));
        assert(read(read_fd, &byte, 1) == 1);
        passed(b, "retained-descriptor-readiness-with-infinite-budget");
        assert(!wait_once(b, -1, 1, &events) && !events);
        passed(b, "negative-descriptor-ignored");
        int closed = dup(read_fd);
        assert(closed >= 0 && closed < FD_SETSIZE && !close(closed));
        errno = 0;
        int result = wait_once(b, closed, 1, &events), error = errno;
        if (b == POLL_WAIT) {
            assert(result == 1 && (events & POLLNVAL));
        } else {
            assert(result == -1 && error == EBADF);
        }
        passed(b, "invalid-descriptor-is-not-timeout");
        signal_control(b, read_fd, false);
        signal_control(b, read_fd, true);
    }
    assert(!pthread_sigmask(SIG_SETMASK, &old_mask, NULL));
    assert(!sigaction(SIGUSR1, &previous, NULL));
    struct sample clock, cpu;
    observe(&clock, CLOCK_ONLY, 0, read_fd, 0);
    observe(&cpu, CPU_LOOP, 0, read_fd, 0);
    assert(cpu.ce > cpu.cb && cpu.re > cpu.rb);
    passed(CLOCK_ONLY, "ordered-clock-only-observation");
    passed(CPU_LOOP, "thread-cpu-accounting-advances-under-work");
}

int main(int argc, char **argv)
{
    bool controls_only = argc == 2 && !strcmp(argv[1], "--controls-only");
    assert(argc == 1 || controls_only);
    int pipe_fds[2];
    assert(!pipe(pipe_fds) && pipe_fds[0] < FD_SETSIZE);
    check_controls(pipe_fds[0], pipe_fds[1]);
    unsigned count = 0;
    if (!controls_only) {
        for (int round = 0; round < ROUNDS; ++round) {
            observe(&samples[count++], CLOCK_ONLY, round, pipe_fds[0], 0);
            observe(&samples[count++], CPU_LOOP, round, pipe_fds[0], 0);
            for (int duration = 0; duration < 2; ++duration) {
                int ms = 1 + ((round + duration) % 2);
                for (int slot = 0; slot < BACKENDS; ++slot) {
                    enum backend b = (round + slot) % BACKENDS;
                    observe(&samples[count++], b, round, pipe_fds[0], ms);
                }
            }
        }
    }
    assert(!close(pipe_fds[0]) && !close(pipe_fds[1]));
    struct timespec m, r, c;
    assert(!clock_getres(CLOCK_MONOTONIC, &m));
    assert(!clock_getres(CLOCK_MONOTONIC_RAW, &r));
    assert(!clock_getres(CLOCK_THREAD_CPUTIME_ID, &c));
    printf("{\"kind\":\"header\",\"schema\":\"knytos.host-poll.v1\","
           "\"glib\":\"%u.%u.%u\",\"rounds\":%d,\"samples\":%u,"
           "\"resolution_ns\":{\"monotonic\":%lld,\"raw\":%lld,\"thread_cpu\":%lld}}\n",
           glib_major_version, glib_minor_version, glib_micro_version,
           controls_only ? 0 : ROUNDS, count,
           (long long)m.tv_sec * 1000000000 + m.tv_nsec,
           (long long)r.tv_sec * 1000000000 + r.tv_nsec,
           (long long)c.tv_sec * 1000000000 + c.tv_nsec);
    for (unsigned i = 0; i < control_count; ++i) {
        printf("{\"kind\":\"control\",\"backend\":\"%s\",\"name\":\"%s\",\"passed\":true}\n",
               names[controls[i].backend], controls[i].name);
    }
    for (unsigned i = 0; i < count; ++i) {
        const struct sample *s = &samples[i];
        printf("{\"kind\":\"sample\",\"index\":%u,\"backend\":\"%s\",\"round\":%d,"
               "\"ms\":%d,\"result\":%d,\"error\":%d,\"revents\":%d,"
               "\"cb\":%"PRId64",\"mb\":%"PRId64",\"rb\":%"PRId64","
               "\"re\":%"PRId64",\"me\":%"PRId64",\"ce\":%"PRId64"}\n",
               i, names[s->backend], s->round, s->ms, s->result, s->error, s->revents,
               s->cb, s->mb, s->rb, s->re, s->me, s->ce);
    }
    return 0;
}
