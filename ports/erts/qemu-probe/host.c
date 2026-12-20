/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "system/knytos-timer-context.h"
#include "system/knytos-timer-probe.h"
#include "qemu/timer.h"

static bool enabled;
static _Thread_local int64_t virtual_now, monotonic_now;
static _Thread_local unsigned clock_reads;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned polls, expiries, unmatched;
static uint64_t epochs[32], last_flags;

bool test_trace_enabled(int id) { (void)id; return enabled; }
int64_t qemu_clock_get_ns(int type)
{
    ++clock_reads;
    errno = ERANGE;
    return type == QEMU_CLOCK_VIRTUAL ? virtual_now : monotonic_now;
}
void trace_knytos_main_poll(uint64_t epoch, int64_t req, int ms, int64_t bv,
    int64_t ev, int64_t bm, int64_t em, int result, int error, unsigned flags)
{
    (void)req;(void)ms;(void)bv;(void)ev;(void)bm;(void)em;
    assert(!error || result < 0);
    pthread_mutex_lock(&lock);
    assert(polls < 32);
    epochs[polls++] = epoch;
    last_flags = flags;
    pthread_mutex_unlock(&lock);
    errno = EPIPE;
}
void trace_knytos_vtimer_expiry(uint64_t epoch, uint32_t cpu, uint64_t cval,
    uint64_t offset, uint64_t period, int64_t v, int64_t m,
    int64_t rv, int64_t rm, unsigned flags)
{
    (void)cpu;(void)cval;(void)offset;(void)period;(void)v;(void)m;
    pthread_mutex_lock(&lock);
    ++expiries;
    if (!epoch) {
        assert(flags & KP_UNMATCHED);
        assert(rv == -1 && rm == -1);
        ++unmatched;
    }
    pthread_mutex_unlock(&lock);
    errno = EPIPE;
}
static void reset(void)
{
    polls=expiries=unmatched=0;last_flags=0;
    virtual_now=monotonic_now=100;clock_reads=0;
}
static void begin(void)
{
    errno=EAGAIN;knytos_probe_poll_begin(1500000);assert(errno==EAGAIN);
    virtual_now=monotonic_now=200;
    errno=EINTR;knytos_probe_poll_return(0);assert(errno==EINTR);
    virtual_now=monotonic_now=250;knytos_probe_timers_begin();
    virtual_now=monotonic_now=300;
}
static void expiry(void)
{
    errno=EBUSY;knytos_probe_vtimer(1,10,0,16);assert(errno==EBUSY);
}
static void finish(void)
{
    unsigned reads=clock_reads;
    errno=EIO;knytos_probe_finish();assert(errno==EIO);
    assert(clock_reads==reads); /* publication uses completed samples only */
}
static void *foreign(void *unused)
{
    (void)unused;
    virtual_now=monotonic_now=999;
    expiry();
    return NULL;
}
static void *worker(void *unused)
{
    (void)unused;
    virtual_now=monotonic_now=100;
    begin();expiry();finish();
    return NULL;
}
int main(void)
{
    reset();enabled=false;begin();expiry();finish();
    assert(!clock_reads && !polls && !expiries);
    puts("disabled hooks perform no clock reads or publication");
    reset();enabled=true;begin();expiry();
    assert(!polls && !expiries);finish();
    assert(polls==1 && expiries==1 && (last_flags>>16)==1);
    puts("deferred publication and errno preservation");
    reset();begin();pthread_t t;assert(!pthread_create(&t,NULL,foreign,NULL));
    assert(!pthread_join(t,NULL));expiry();finish();
    assert(polls==1 && expiries==2 && unmatched==1);
    puts("foreign-thread callback cannot adopt another poll epoch");
    reset();begin();for(unsigned i=0;i<KP_CAPACITY+1;++i)expiry();finish();
    assert(polls==1 && expiries==KP_CAPACITY && (last_flags&KP_OVERFLOW));
    puts("fixed sample capacity reports whole-epoch overflow");
    reset();pthread_t a,b;assert(!pthread_create(&a,NULL,worker,NULL));
    assert(!pthread_create(&b,NULL,worker,NULL));assert(!pthread_join(a,NULL));
    assert(!pthread_join(b,NULL));assert(polls==2 && epochs[0]!=epochs[1]);
    puts("concurrent producers retain distinct same-thread epochs");
    struct kp_context c={0};kp_begin(&c,0,1,1,10,10);assert(!c.active && c.flags);
    kp_begin(&c,1,1,1,10,10);kp_run(&c,11,11);assert(c.flags&KP_INVALID);
    kp_begin(&c,1,1,1,10,10);kp_return(&c,0,0,9,11);assert(c.flags&KP_INVALID);
    puts("zero epoch, phase error and reversed clock are explicit");
    assert(qemu_timeout_ns_to_ms(-1)==-1 && qemu_timeout_ns_to_ms(0)==0);
    assert(qemu_timeout_ns_to_ms(1)==1 && qemu_timeout_ns_to_ms(999999)==1);
    assert(qemu_timeout_ns_to_ms(1000000)==1 && qemu_timeout_ns_to_ms(1000001)==2);
    assert(qemu_timeout_ns_to_ms((int64_t)INT32_MAX*1000000+1)==INT32_MAX);
    puts("original upstream timeout conversion boundaries");
    return 0;
}
