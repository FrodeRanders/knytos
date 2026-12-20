/* SPDX-License-Identifier: Apache-2.0 */
#include <limits.h>
#include <stdatomic.h>
#include <stdio.h>
#include "knytos.h"
#include "erts_wait_probe.h"

_Static_assert(ATOMIC_LLONG_LOCK_FREE == 2 && ATOMIC_LONG_LOCK_FREE == 2,
               "Wait observations require lock-free 64-bit atomic words");
struct observation {
    _Atomic uint64_t sequence, requested, rounded, elapsed, status;
};
static struct observation observations[KNYTOS_WAIT_PROBE_CAPACITY];
static _Atomic uint64_t next;

bool knytos_erts_wait_probe_accepting(void)
{
    return atomic_load_explicit(&next,memory_order_seq_cst) < KNYTOS_WAIT_PROBE_LIMIT;
}

int knytos_erts_wait_probe_record(uint64_t requested_ns, uint64_t rounded_ms,
                                uint64_t elapsed_ns, int status)
{
    if (!requested_ns || requested_ns > KNYTOS_WAIT_PROBE_MAX_NS
        || rounded_ms != requested_ns/1000000 + (requested_ns%1000000 != 0)
        || (status != KNYTOS_OK && status != KNYTOS_DEADLINE)) return KNYTOS_INVALID;
    if (!knytos_erts_wait_probe_accepting()) return KNYTOS_OK;
    uint64_t index = atomic_fetch_add_explicit(&next,1,memory_order_seq_cst);
    if (index >= KNYTOS_WAIT_PROBE_LIMIT) return KNYTOS_OK;
    struct observation *slot = &observations[index%KNYTOS_WAIT_PROBE_CAPACITY];
    uint64_t previous = atomic_load_explicit(&slot->sequence,memory_order_seq_cst);
    /* A preempted writer keeps its slot. A wrapping publisher skips it rather
     * than racing that writer's later stores. No retry or readiness wait. */
    if ((previous&1) || !atomic_compare_exchange_weak_explicit(&slot->sequence,&previous,
            index*2+1,memory_order_seq_cst,memory_order_seq_cst)) return KNYTOS_OK;
    atomic_store_explicit(&slot->requested,requested_ns,memory_order_seq_cst);
    atomic_store_explicit(&slot->rounded,rounded_ms*1000000,memory_order_seq_cst);
    atomic_store_explicit(&slot->elapsed,elapsed_ns,memory_order_seq_cst);
    atomic_store_explicit(&slot->status,(uint64_t)status,memory_order_seq_cst);
    atomic_store_explicit(&slot->sequence,index*2+2,memory_order_seq_cst);
    return KNYTOS_OK;
}

int knytos_erts_wait_probe_report(uint64_t sequence)
{
    if (!knytos_thread_is_startup()) return KNYTOS_INVALID;
    uint64_t end = atomic_load_explicit(&next,memory_order_seq_cst);
    if (end > KNYTOS_WAIT_PROBE_LIMIT) end = KNYTOS_WAIT_PROBE_LIMIT;
    uint64_t first = end > KNYTOS_WAIT_PROBE_CAPACITY ? end-KNYTOS_WAIT_PROBE_CAPACITY : 0;
    uint64_t requested=0,rounded=0,elapsed=0,maximum=0;
    unsigned count=0,lost=0,deadlines=0,ready=0,early=0;
    for (uint64_t index=first;index<end;++index) {
        struct observation *slot = &observations[index%KNYTOS_WAIT_PROBE_CAPACITY];
        uint64_t expected=index*2+2;
        if (atomic_load_explicit(&slot->sequence,memory_order_seq_cst)!=expected) { ++lost;continue; }
        uint64_t request=atomic_load_explicit(&slot->requested,memory_order_seq_cst);
        uint64_t round=atomic_load_explicit(&slot->rounded,memory_order_seq_cst);
        uint64_t duration=atomic_load_explicit(&slot->elapsed,memory_order_seq_cst);
        uint64_t status=atomic_load_explicit(&slot->status,memory_order_seq_cst);
        /* SC payload/sequence operations keep every load between validation
         * points in one total order. A replacement is rejected without a C
         * data race or an observation assembled from two episodes. */
        if (atomic_load_explicit(&slot->sequence,memory_order_seq_cst)!=expected) { ++lost;continue; }
        ++count;
        if (status==KNYTOS_OK) { ++ready;continue; }
        if (status!=KNYTOS_DEADLINE || UINT64_MAX-requested<request
            || UINT64_MAX-rounded<round || UINT64_MAX-elapsed<duration) return KNYTOS_OVERFLOW;
        ++deadlines;
        requested+=request;rounded+=round;elapsed+=duration;
        if (duration>maximum) maximum=duration;
        if (duration<round) ++early;
    }
    char message[240];
    int length=snprintf(message,sizeof(message),
        "BEAM wait seq=%llu total=%llu n=%u lost=%u deadlines=%u ready=%u req_ns=%llu round_ns=%llu actual_ns=%llu max_ns=%llu early=%u",
        (unsigned long long)sequence,(unsigned long long)end,count,lost,deadlines,ready,
        (unsigned long long)requested,(unsigned long long)rounded,
        (unsigned long long)elapsed,(unsigned long long)maximum,early);
    if (length<=0 || (size_t)length>=sizeof(message)) return KNYTOS_OVERFLOW;
    uint32_t truncated=0;
    int status=knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.wait",9,message,(size_t)length,&truncated);
    return status!=KNYTOS_OK ? status : truncated ? KNYTOS_OVERFLOW : KNYTOS_OK;
}
