/* SPDX-License-Identifier: Apache-2.0 */
#ifdef HAVE_CONFIG_H
#include "config.h"
#endif
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
#include "sys.h"
#include "global.h"
#include "erl_thr_progress.h"
#include "erl_poll.h"
#include "erl_check_io.h"
#include "erts_poll_native.h"
#include "erts_alloc_bootstrap.h"
#ifdef ERTS_KNYTOS_TIME_CORE
#include "erts_time_core.h"
#include "erl_time.h"
_Static_assert(ERTS_COMPILE_TIME_MONOTONIC_TIME_UNIT == 1000000000,
               "Native deadline conversion requires nanosecond ERTS units");
#endif
#pragma GCC diagnostic pop

struct source {
    uint64_t token;
    struct knytos_poll_result result;
    int registered, armed, ready;
};
struct erts_pollset {
    /* Rust owns every completion and the CQ lease behind this ABI pointer. */
    struct knytos_pollset *backend;
    struct source sources[KNYTOS_POLLSET_CAPACITY];
};
static unsigned phase;
static ErtsPollSet *owner;

static int startup(ErtsPollSet *set)
{
    /* Role precedes reads of startup-owned mutable state. */
    return knytos_thread_is_startup() && phase == 3 && set && set == owner && set->backend;
}
static struct source *find(ErtsPollSet *set, ErtsSysFdType token)
{
    if (!token || token == ERTS_SYS_FD_INVALID) return NULL;
    for (unsigned n=0;n<KNYTOS_POLLSET_CAPACITY;++n)
        if (set->sources[n].token == token) return &set->sources[n];
    return NULL;
}
void erts_poll_init(int *concurrent_waiters)
{
    if (!knytos_thread_is_startup()) erts_thr_fatal_error(EINVAL,"initialize native poll backend");
    if (phase || !erts_knytos_allocator_prefix_ready())
        erts_thr_fatal_error(EINVAL,"initialize native poll backend");
    phase=1;
    if (concurrent_waiters) *concurrent_waiters=0;
}
ErtsPollSet *erts_poll_create_pollset(int id)
{
    if (!knytos_thread_is_startup()) erts_thr_fatal_error(EINVAL,"create native pollset");
    if (phase!=1 || id!=0) erts_thr_fatal_error(EINVAL,"create native pollset");
    phase=2;
    owner=erts_alloc(ERTS_ALC_T_POLLSET,sizeof(*owner));
    memset(owner,0,sizeof(*owner));
    if (knytos_pollset_create(&owner->backend)!=KNYTOS_OK)
        erts_thr_fatal_error(ENOMEM,"prepare native pollset");
    phase=3;
    return owner;
}
ErtsPollEvents erts_poll_control(ErtsPollSet *set, ErtsSysFdType token,
                                ErtsPollOp op, ErtsPollEvents events, int *wake)
{
    if (!startup(set) || !wake || (*wake!=0 && *wake!=1)) return ERTS_POLL_EV_NVAL;
    struct source *source=find(set,token);
    if (!source || (op!=ERTS_POLL_OP_ADD && op!=ERTS_POLL_OP_MOD && op!=ERTS_POLL_OP_DEL)
        || (op!=ERTS_POLL_OP_DEL && events!=0 && events!=ERTS_POLL_EV_IN)
        || (op!=ERTS_POLL_OP_ADD && !source->registered)) return ERTS_POLL_EV_NVAL;
    if (op==ERTS_POLL_OP_DEL) {
        source->registered=source->armed=0;
        *wake=0;
        return 0;
    }
    source->registered=1; source->armed=events==ERTS_POLL_EV_IN;
    *wake=0;
    return events;
}
static int collect(ErtsPollSet *set, ErtsPollResFd *results, int capacity)
{
    int count=0;
    for (unsigned n=0;n<KNYTOS_POLLSET_CAPACITY && count<capacity;++n) {
        struct source *source=&set->sources[n];
        if (!source->token || !source->registered || !source->armed || !source->ready) continue;
        ERTS_POLL_RES_SET_FD(&results[count],source->token);
        ERTS_POLL_RES_SET_EVTS(&results[count],source->result.status==KNYTOS_OK ? ERTS_POLL_EV_IN : ERTS_POLL_EV_ERR);
        source->armed=0;
        ++count;
    }
    return count;
}
int erts_poll_wait(ErtsPollSet *set, ErtsPollResFd results[], int *length,
                   ErtsThrPrgrData *tpd, ErtsMonotonicTime timeout_time)
{
    if (!startup(set) || !results || !length || *length<=0) return EINVAL;
    /* Managed participation still needs its real scheduler publication. Finite
     * times use the initialized common clock, never an OS-counter substitute. */
    if (tpd) return ENOTSUP;
    int finite = timeout_time!=ERTS_POLL_NO_TIMEOUT && timeout_time!=ERTS_POLL_INF_TIMEOUT;
#ifdef ERTS_KNYTOS_TIME_CORE
    if (finite && !erts_knytos_time_core_ready()) return ENOTSUP;
#else
    if (finite) return ENOTSUP;
#endif
    for (;;) {
        int ready=collect(set,results,*length);
        if (ready) { *length=ready; return 0; }
        struct knytos_poll_result result;
        int64_t milliseconds = timeout_time==ERTS_POLL_NO_TIMEOUT ? 0 : -1;
#ifdef ERTS_KNYTOS_TIME_CORE
        if (finite) {
            ErtsMonotonicTime now = erts_get_monotonic_time(NULL);
            __int128 remaining = (__int128)timeout_time - now;
            /* Round up only the remaining interval. Every unrelated source
             * wake reuses the original absolute ERTS deadline. */
            milliseconds = remaining <= 0 ? 0 : (int64_t)((remaining + 999999) / 1000000);
        }
#endif
        int status=knytos_pollset_wait(set->backend,milliseconds,&result);
        if (status==KNYTOS_OK) {
            struct source *source=find(set,result.token);
            if (!source || source->ready) erts_thr_fatal_error(EINVAL,"observe native poll source");
            source->result=result; source->ready=1;
            continue;
        }
        if (status==KNYTOS_DEADLINE || status==KNYTOS_POLLSET_INTERRUPTED) {
#ifdef ERTS_KNYTOS_TIME_CORE
            if (finite && status==KNYTOS_DEADLINE && erts_get_monotonic_time(NULL) < timeout_time)
                continue;
#endif
            *length=0;
            return status==KNYTOS_DEADLINE ? ETIMEDOUT : EINTR;
        }
        /* Rejection is never the upstream EAGAIN/restart path. All accepted
         * sources and caller outputs remain intact for explicit observation. */
        return status==KNYTOS_WAIT_REJECTED ? ENOMEM : status==KNYTOS_SHUTDOWN ? ECANCELED : EIO;
    }
}
void erts_poll_interrupt(ErtsPollSet *set, int value)
{
    /* The backend pointer is immutable through peer borrows; close requires
     * their exact joins. No startup-owned phase/global is read by a peer. */
    if (!set || !set->backend || (value!=0 && value!=1)
        || knytos_pollset_interrupt(set->backend,value)!=KNYTOS_OK)
        erts_thr_fatal_error(EINVAL,"interrupt native pollset");
}
int erts_poll_max_fds(void) { return KNYTOS_POLLSET_CAPACITY; }
void erts_poll_info(ErtsPollSet *set, ErtsPollInfo *info)
{
    if (!startup(set) || !info) erts_thr_fatal_error(EINVAL,"inspect native pollset");
    ErtsPollInfo prepared={0};
    prepared.primary="knytos";
    prepared.memory_size=sizeof(*set)+knytos_pollset_storage_size();
    prepared.max_fds=KNYTOS_POLLSET_CAPACITY; prepared.poll_threads=1;
    for (unsigned n=0;n<KNYTOS_POLLSET_CAPACITY;++n) {
        prepared.poll_set_size+=set->sources[n].registered;
        prepared.active_fds+=set->sources[n].armed;
    }
    *info=prepared;
}
void erts_poll_get_selected_events(ErtsPollSet *set, ErtsPollEvents events[], int length)
{
    if (!startup(set) || length<0 || length>KNYTOS_POLLSET_CAPACITY || (length && !events))
        erts_thr_fatal_error(EINVAL,"inspect native poll events");
    /* Non-contiguous tokens cannot index a Unix FD array. NONE means unknown,
     * distinct from zero selected events, as required by the common API. */
    for (int n=0;n<length;++n) events[n]=ERTS_POLL_EV_NONE;
}
int erts_knytos_poll_timer(ErtsPollSet *set, uint64_t milliseconds, ErtsSysFdType *token)
{
    if (!startup(set) || !token) return EINVAL;
    struct source *slot=NULL;
    for (unsigned n=0;n<KNYTOS_POLLSET_CAPACITY;++n) if (!set->sources[n].token) {slot=&set->sources[n];break;}
    if (!slot) return ENOSPC;
    uint64_t id;
    int status=knytos_pollset_timer(set->backend,milliseconds,&id);
    if (status!=KNYTOS_OK) return status==KNYTOS_OVERFLOW ? EOVERFLOW : ENOMEM;
    slot->token=id;
    *token=id;
    return 0;
}
int erts_knytos_poll_result(ErtsPollSet *set, ErtsSysFdType token, struct knytos_poll_result *result)
{
    if (!startup(set) || !result) return EINVAL;
    struct source *source=find(set,token);
    if (!source) return EINVAL;
    if (!source->ready) return EAGAIN;
    *result=source->result;
    return 0;
}
int erts_knytos_poll_source_close(ErtsPollSet *set, ErtsSysFdType token)
{
    if (!startup(set)) return EINVAL;
    struct source *source=find(set,token);
    if (!source) return EINVAL;
    if (source->registered) return EBUSY;
    if (!source->ready && knytos_pollset_cancel(set->backend,token)!=KNYTOS_OK) return EIO;
    memset(source,0,sizeof(*source));
    return 0;
}
int erts_knytos_poll_close(ErtsPollSet *set)
{
    if (!startup(set)) return EINVAL;
    if (knytos_pollset_destroy(set->backend)!=KNYTOS_OK) return EIO;
    set->backend=NULL;
    phase=4;
    return 0;
}
void erts_knytos_init_check_io(void)
{
    char *args[]={"beam.knytos","-IOt","1","-IOp","1","-IOs","false",NULL};
    int count=7;
    erts_init_check_io(&count,args);
    if (count!=1) erts_thr_fatal_error(EINVAL,"consume native I/O arguments");
}
