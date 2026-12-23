/* SPDX-License-Identifier: Apache-2.0 */
/* Included only by the two-normal-scheduler shutdown fixture. */
#include <stdatomic.h>
#include "erts_poll_native.h"
#include "ethr_extensions.h"
#ifdef ERTS_KNYTOS_RPC_STOP_PROBE
#include "rpc-stop-probe.h"
#endif

extern void knytos_join_wake_schedulers(void);
extern void knytos_join_drain_dispatcher(void);

enum { JOIN_SCHEDULERS = 5, JOIN_WORKERS = 6 };
static struct {
    ErtsPollSet *set;
#ifdef ERTS_KNYTOS_BUSY_JOIN_PROBE
    ErtsSysFdType timer;
    uint64_t armed_ns;
#endif
    atomic_int dispatched, stopping, release;
    atomic_uint schedulers, dispatcher;
    int poked, closing;
} cohort;

#ifdef ERTS_KNYTOS_BUSY_JOIN_PROBE
/* The Rust pollset retains the completion. This unregistered token is only
 * a source selector. Never let a cached expiration masquerade as cancellation. */
enum { BUSY_TIMER_MS = 60000 };
static void busy_timer_start(void)
{
    assert(knytos_clock_monotonic_ns(&cohort.armed_ns) == KNYTOS_OK);
    assert(erts_knytos_poll_timer(cohort.set, BUSY_TIMER_MS, &cohort.timer) == 0);
    note("BEAM busy timer armed");
}

static void busy_timer_cancel(void)
{
    struct knytos_poll_result result;
    uint64_t now;
    assert(erts_knytos_poll_result(cohort.set, cohort.timer, &result) == EAGAIN);
    assert(erts_knytos_poll_source_close(cohort.set, cohort.timer) == 0);
    assert(knytos_clock_monotonic_ns(&now) == KNYTOS_OK);
    assert(now >= cohort.armed_ns && now - cohort.armed_ns < BUSY_TIMER_MS * UINT64_C(1000000));
    assert(erts_knytos_poll_result(cohort.set, cohort.timer, &result) == EINVAL);
    note("BEAM busy timer cancelled");
}
#endif

/* halt/2 holds the process lock. Only publish intent here. The first idle
 * worker notifies startup after releasing its run queue and event borrow. */
int knytos_join_init_halt(Eterm pid)
{
    if (pid != stop.init || !atomic_load_explicit(&cohort.dispatched, memory_order_acquire))
        return 0;
    atomic_store_explicit(&cohort.stopping, 1, memory_order_release);
    return 1;
}

int knytos_join_stopping(void)
{
    return atomic_load_explicit(&cohort.stopping, memory_order_acquire);
}

/* No worker destroys thread-local events or dispatcher stack callbacks
 * while any VM participant could still use them. The bitmap is readiness
 * only. The ethread roster keeps every original generation until join. */
static void join_wait(atomic_uint *arrivals)
{
    unsigned slot = ethr_self().slot;
    assert(slot > 0 && slot <= JOIN_WORKERS);
    unsigned bit = 1u << slot;
    unsigned old = atomic_fetch_or_explicit(arrivals, bit, memory_order_acq_rel);
    assert(!(old & bit));
    erts_poll_interrupt(cohort.set, 1);
    while (!atomic_load_explicit(&cohort.release, memory_order_acquire))
        assert(knytos_thread_wait_event() == KNYTOS_OK);
    ethr_thr_exit(NULL);
}

void knytos_join_idle(void)
{
    if (knytos_join_stopping()) join_wait(&cohort.schedulers);
}

void knytos_join_dispatcher_idle(void)
{
    join_wait(&cohort.dispatcher);
}

/* Called by startup after resetting the interrupt and before re-entering
 * check_io. No new VM work may be attempted after the release store. */
void knytos_join_step(void)
{
    if (!knytos_join_stopping()) return;
    uint64_t deadline;
    assert(knytos_stop_checkpoint(&deadline));
    if (!cohort.poked) {
        cohort.poked = 1;
        knytos_join_wake_schedulers();
    }
    unsigned schedulers = atomic_load_explicit(&cohort.schedulers, memory_order_acquire);
    if (__builtin_popcount(schedulers) != JOIN_SCHEDULERS) return;
    if (!cohort.closing) {
        cohort.closing = 1;
        note("BEAM stop schedulers idle=5");
        knytos_join_drain_dispatcher();
    }
    unsigned dispatcher = atomic_load_explicit(&cohort.dispatcher, memory_order_acquire);
    if (!dispatcher) return;
    assert(!(dispatcher & schedulers));
    assert((schedulers | dispatcher) == (1u << (JOIN_WORKERS + 1)) - 2);
    note("BEAM stop dispatcher drained");
    atomic_store_explicit(&cohort.release, 1, memory_order_release);
    for (unsigned i = 1; i <= JOIN_WORKERS; ++i)
        assert(knytos_thread_signal(i) == KNYTOS_OK);
    assert(knytos_ethr_threads_shutdown() == 0);
    assert(knytos_stop_checkpoint(&deadline));
    note("BEAM stop workers joined=6");
#ifdef ERTS_KNYTOS_RPC_STOP_PROBE
    rpc_join();
#endif
    assert(knytos_ethr_ts_events_clear() == 0);
#ifdef ERTS_KNYTOS_BUSY_JOIN_PROBE
    busy_timer_cancel();
#endif
    assert(erts_knytos_poll_close(cohort.set) == 0);
    knytos_console_flush();
    note("BEAM stop pollset closed");
    assert(knytos_stop_checkpoint(&deadline));
    knytos_shutdown_complete();
}
