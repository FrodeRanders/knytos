/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_POLL_WAKE_H
#define KNYTOS_ERTS_POLL_WAKE_H

#include <stdint.h>
#include "ethread.h"

#if !defined(ERTS_KNYTOS) || !defined(KNYTOS_SERVICE_WORKER)
#error "Native poll wake requires the Knytos service-worker platform"
#endif

/* Native implementation of the upstream opaque poll-thread identity. This
 * holder owns one ethread event; its C-ABI backing and each waiter's private
 * CQ remain Rust-owned. Initialize zeroed storage once, never copy an initialized holder, and retain it through all
 * producer/waiter borrows, and close only with exclusive lifetime access.
 * No descriptor set, driver readiness or managed-progress registration is
 * represented by this notification owner. */
struct erts_poll_thread {
    ethr_event interrupt;
};

int erts_knytos_poll_wake_init(struct erts_poll_thread *owner);
/* EBUSY preserves the complete owner; successful close empties it. */
int erts_knytos_poll_wake_close(struct erts_poll_thread *owner);
/* -1 waits indefinitely and needs an arranged producer/terminal path.
 * Nonnegative nanoseconds retain one native monotonic deadline across hints.
 * An interrupt is a hint: reset, then recheck the actual resource before wait. */
int erts_knytos_poll_wake_wait(struct erts_poll_thread *owner, int64_t timeout_ns);

#endif
