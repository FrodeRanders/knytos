/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _DARWIN_C_SOURCE 1
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <glib.h>
#include <mach/mach_time.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/event.h>
#include <sys/time.h>
#include <unistd.h>

static int64_t passthrough;
static int observed_queue;
static int simultaneous;
static volatile sig_atomic_t interrupted;
static enum { NORMAL, ADD_ERROR, INTERRUPT_ADD, WRONG_TIMER } fault;

static int qemu_poll_ns(GPollFD *fds, guint count, int64_t ns)
{
    assert(count == 1 && fds);
    passthrough = ns;
    return 17;
}

/* Interpose only in this test. Exercise real GLib select and kernel events. */
static int observe_poll(GPollFD *fds, guint count, int timeout)
{
    int n;

    assert(count && timeout == -1);
    observed_queue = fds[count - 1].fd;
    if (simultaneous) {
        /* Wait on just the timer first so both are ready for the real call. */
        GPollFD timer = fds[count - 1];
        assert(g_poll(&timer, 1, 1000) == 1 && timer.revents == G_IO_IN);
    }
    n = g_poll(fds, count, timeout);
    if (simultaneous) {
        assert(n == 2 && fds[count - 1].revents == G_IO_IN);
    }
    return n;
}

static int observe_kevent(int fd, const struct kevent64_s *changes, int count,
                          struct kevent64_s *events, int capacity,
                          unsigned flags, const struct timespec *timeout)
{
    struct kevent64_s missing;
    int n;

    observed_queue = fd;
    if (count && fault == ADD_ERROR) {
        /* Generate a real ENOENT receipt for this queue and timer identity. */
        missing = *changes;
        missing.flags = EV_DELETE | EV_RECEIPT;
        changes = &missing;
    }
    n = kevent64(fd, changes, count, events, capacity, flags, timeout);
    if (count && fault == INTERRUPT_ADD) {
        assert(n == 1 && (events->flags & EV_ERROR) && !events->data);
        errno = EINTR; /* hide successful installation from the owner */
        return -1;
    }
    if (!count && fault == WRONG_TIMER) {
        assert(n == 1);
        events->udata++;
    }
    return n;
}

#define kevent64 observe_kevent
#define g_poll observe_poll
#include "../qemu-probe/darwin-poll.h"
#undef g_poll
#undef kevent64

static void check_disposed(void)
{
    assert(observed_queue >= 0);
    assert(fcntl(observed_queue, F_GETFD) == -1 && errno == EBADF);
    observed_queue = -1;
}

static void on_alarm(int number)
{
    interrupted = number;
}

int main(void)
{
    int pipefd[2];
    char byte = 'x';
    mach_timebase_info_data_t scale;
    const int64_t requests[] = { 1, 100, 10000, 500001, 1500000, 10000000 };
    const int64_t other[] = { -1, 0, 10000001, INT64_MAX };

    assert(pipe(pipefd) == 0);
    GPollFD fds[] = { { .fd = pipefd[0], .events = G_IO_IN },
                      { .fd = pipefd[1], .events = G_IO_OUT } };
    assert(mach_timebase_info(&scale) == KERN_SUCCESS);
    for (unsigned i = 0; i < G_N_ELEMENTS(other); ++i) {
        assert(knytos_darwin_poll_ns(fds, 1, other[i]) == 17);
        assert(passthrough == other[i]);
    }
    puts("unchanged infinite, zero, long and maximum arguments");
    for (unsigned i = 0; i < G_N_ELEMENTS(requests); ++i) {
        uint64_t start = mach_absolute_time();
        fds[0].revents = G_IO_IN;
        assert(knytos_darwin_poll_ns(fds, 1, requests[i]) == 0);
        assert((mach_absolute_time() - start) * scale.numer >=
               (uint64_t)requests[i] * scale.denom);
        assert(fds[0].revents == 0);
        check_disposed();
    }
    assert(knytos_darwin_poll_ns(NULL, 0, 100000) == 0);
    check_disposed();
    puts("no early expiry, cleared revents, timer-only wait and queue release");
    assert(write(pipefd[1], &byte, 1) == 1);
    for (int i = 0; i < 128; ++i) {
        assert(knytos_darwin_poll_ns(fds, 2, 10000000) == 2);
        assert(fds[0].revents == G_IO_IN && fds[1].revents == G_IO_OUT);
        check_disposed();
    }
    puts("concurrent read/write, early disposal and descriptor reuse");
    simultaneous = 1;
    assert(knytos_darwin_poll_ns(fds, 1, 250000) == 1 && fds[0].revents == G_IO_IN);
    check_disposed();
    simultaneous = 0;
    assert(read(pipefd[0], &byte, 1) == 1);
    puts("simultaneous timer and input retain the original count");

    struct sigaction action = { .sa_handler = on_alarm };
    struct itimerval alarm = { .it_value.tv_usec = 1000 };
    assert(!sigemptyset(&action.sa_mask) && !sigaction(SIGALRM, &action, NULL));
    assert(!setitimer(ITIMER_REAL, &alarm, NULL));
    assert(knytos_darwin_poll_ns(fds, 1, 10000000) == -1 && errno == EINTR);
    assert(interrupted == SIGALRM);
    check_disposed();
    assert(knytos_darwin_poll_ns(fds, 1, 200000) == 0);
    check_disposed();
    puts("EINTR propagated, timer cancelled, clean subsequent expiry");

    fault = ADD_ERROR;
    assert(knytos_darwin_poll_ns(fds, 1, 1000000) == -1 && errno == ENOENT);
    check_disposed();
    fault = INTERRUPT_ADD;
    assert(knytos_darwin_poll_ns(fds, 1, 1000000) == -1 && errno == EINTR);
    check_disposed();
    fault = WRONG_TIMER;
    assert(knytos_darwin_poll_ns(fds, 1, 1000000) == -1 && errno == EIO);
    check_disposed();
    fault = NORMAL;
    puts("registration error, uncertain submission and wrong timer rejected");

    GPollFD invalid = { .fd = dup(pipefd[0]), .events = G_IO_IN };
    assert(invalid.fd >= 0 && !close(invalid.fd));
    assert(knytos_darwin_poll_ns(&invalid, 1, 500000) == -1 && errno == EBADF);
    assert(fcntl(invalid.fd, F_GETFD) == -1 && errno == EBADF);
    assert(!close(pipefd[1]));
    assert(knytos_darwin_poll_ns(fds, 1, 10000000) == 1 && fds[0].revents == G_IO_IN);
    check_disposed();
    assert(read(pipefd[0], &byte, 1) == 0 && !close(pipefd[0]));
    puts("invalid descriptor stays invalid, pipe EOF remains readable");
    return 0;
}
