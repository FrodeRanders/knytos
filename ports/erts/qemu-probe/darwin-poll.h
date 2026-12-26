/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Opt-in QEMU 11.1.3 Darwin main loop. Include after qemu/timer.h. */
#ifndef KNYTOS_DARWIN_POLL_H
#define KNYTOS_DARWIN_POLL_H

#include <mach/mach_time.h>
#include <sys/event.h>

/* A fresh, private kqueue gives each call a unique timer namespace. The
 * ordinary fds stay borrowed. No timer or registration survives this call. */
typedef struct KnytosPoll {
    int queue;
    uint64_t deadline;
    GPollFD *interests;
} KnytosPoll;

static int knytos_poll_wait(KnytosPoll *wait, guint count)
{
    struct kevent64_s timer, event;
    int n;

    EV_SET64(&timer, 1, EVFILT_TIMER,
             EV_ADD | EV_ENABLE | EV_ONESHOT | EV_RECEIPT,
             NOTE_MACHTIME | NOTE_ABSOLUTE | NOTE_CRITICAL,
             wait->deadline, wait->deadline, 0, 0);
    n = kevent64(wait->queue, &timer, 1, &event, 1, 0, NULL);
    if (n < 0) {
        return -1;
    }
    if (n != 1 || !(event.flags & EV_ERROR) || event.ident != 1 ||
        event.filter != EVFILT_TIMER || event.udata != wait->deadline) {
        errno = EIO;
        return -1;
    }
    if (event.data) {
        errno = event.data;
        return -1;
    }

    /* Select on the queue itself, alongside the unmodified GLib interests.
     * Only the timer carries a timeout. Preserve the caller's EINTR path. */
    wait->interests[count] = (GPollFD){ .fd = wait->queue, .events = G_IO_IN };
    n = g_poll(wait->interests, count + 1, -1);
    if (n < 0) {
        return -1;
    }
    if (!n) {
        errno = EIO;
        return -1;
    }
    if (wait->interests[count].revents) {
        int received;

        /* One consume after notification. Never start another wait here. */
        received = kevent64(wait->queue, NULL, 0, &event, 1,
                            KEVENT_FLAG_IMMEDIATE, NULL);
        if (received < 0) {
            return -1;
        }
        if (wait->interests[count].revents != G_IO_IN || received != 1 ||
            (event.flags & EV_ERROR) || event.filter != EVFILT_TIMER ||
            event.ident != 1 || event.udata != wait->deadline ||
            event.data != 1 || mach_absolute_time() < wait->deadline) {
            errno = EIO;
            return -1;
        }
        n--; /* Keep concurrent fd readiness, excluding only our queue. */
    }
    return n;
}

static int knytos_darwin_poll_ns(GPollFD *fds, guint count, int64_t timeout)
{
    mach_timebase_info_data_t scale;
    KnytosPoll wait;
    uint64_t start, ticks;
    int ret, saved_errno;

    if (timeout <= 0 || timeout > 10000000 || count >= FD_SETSIZE) {
        return qemu_poll_ns(fds, count, timeout);
    }
    start = mach_absolute_time();
    if (mach_timebase_info(&scale) != KERN_SUCCESS ||
        !scale.numer || !scale.denom) {
        errno = EIO;
        return -1;
    }
    /* 10^7 ns times a 32-bit denominator fits. Round upward once. */
    ticks = ((uint64_t)timeout * scale.denom + scale.numer - 1) / scale.numer;
    if (start > INT64_MAX - ticks) {
        errno = EOVERFLOW;
        return -1;
    }
    wait.deadline = start + ticks;
    wait.interests = g_new(GPollFD, count + 1);
    for (guint i = 0; i < count; i++) {
        fds[i].revents = 0;
        wait.interests[i] = fds[i];
    }
    wait.queue = kqueue();
    ret = -1;
    if (wait.queue >= 0) {
        if (wait.queue >= FD_SETSIZE) {
            errno = EMFILE;
            goto out;
        }
        for (guint i = 0; i < count; i++) {
            if (fds[i].fd == wait.queue) {
                /* An invalid input must not become our new timer fd. */
                errno = EBADF;
                goto out;
            }
        }
        ret = knytos_poll_wait(&wait, count);
        if (ret >= 0) {
            for (guint i = 0; i < count; i++) {
                fds[i].revents = wait.interests[i].revents;
            }
        }
    }
out:
    saved_errno = errno;
    /* Closing the only queue reference also cancels an unconsumed timer,
     * including interrupted submission. Never retry an uncertain fd close. */
    if (wait.queue >= 0 && close(wait.queue) != 0) {
        g_error("Could not dispose of the main-loop timer queue");
    }
    g_free(wait.interests);
    errno = saved_errno;
    return ret;
}

#endif
