/* SPDX-License-Identifier: Apache-2.0 */
#ifdef HAVE_CONFIG_H
#include "config.h"
#endif
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
#include "sys.h"
#include "global.h"
#include "erl_check_io.h"
#include "erts_poll_wake.h"
#pragma GCC diagnostic pop

int erts_knytos_poll_wake_init(struct erts_poll_thread *owner)
{
    if (!owner || owner->interrupt.native) return EINVAL;
    /* Prepare the sole fallible resource before publishing into the holder.
     * This C adapter borrows the native ABI; it never owns a scalar CQ/cap. */
    ethr_event prepared = {0};
    int status = ethr_event_init(&prepared);
    if (status) return status;
    owner->interrupt = prepared;
    return 0;
}

int erts_knytos_poll_wake_close(struct erts_poll_thread *owner)
{
    if (!owner || !owner->interrupt.native) return EINVAL;
    return ethr_event_destroy(&owner->interrupt);
}

int erts_knytos_poll_wake_wait(struct erts_poll_thread *owner, int64_t timeout_ns)
{
    if (!owner || !owner->interrupt.native || timeout_ns < -1) return EINVAL;
    return ethr_event_twait(&owner->interrupt, timeout_ns);
}

void erts_check_io_interrupt(struct erts_poll_thread *owner, int set)
{
    /* Upstream permits a NULL poll thread when no poll set is assigned. */
    if (!owner) return;
    if (!owner->interrupt.native || (set != 0 && set != 1))
        erts_thr_fatal_error(EINVAL, "set poll interrupt");
    if (set) ethr_event_set(&owner->interrupt);
    else ethr_event_reset(&owner->interrupt);
}
