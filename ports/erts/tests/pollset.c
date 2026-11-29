/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "knytos.h"
#include "config.h"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
#include "sys.h"
#include "global.h"
#include "erts_alloc_bootstrap.h"
#pragma GCC diagnostic pop

#ifndef CASE
#define CASE 208
#endif
static struct knytos_pollset *set;
static uint64_t retained;
static uint64_t blocks(void) {
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats)==KNYTOS_OK); return stats.blocks;
}
static uint64_t now(void) {
    uint64_t ns; assert(knytos_clock_monotonic_ns(&ns)==KNYTOS_OK); return ns;
}
static void log_record(const char *body) {
    uint32_t flag=77;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.io.pollset",15,body,strlen(body),&flag)==KNYTOS_OK && !flag);
}
static void finalizer(void) {
    assert(blocks()==retained);
    log_record("ERTS POLLSET unclosed exit retains typed owner and accepted timer before terminal fence PASS");
}
static void noise(void *unused) {
    (void)unused;
    /* Deliberate bounded unrelated-wake pressure, not a production wait loop. */
    for(unsigned n=0;n<150;++n) { knytos_event_signal(); assert(knytos_thread_wait(2)==KNYTOS_DEADLINE); }
}
static void interrupt(void *unused) {
    (void)unused;
    struct knytos_pollset *other=set;
    struct knytos_poll_result output={0};
    uint64_t id=77;
    assert(knytos_pollset_create(&other)==KNYTOS_INVALID && other==set);
    assert(knytos_pollset_timer(set,0,&id)==KNYTOS_INVALID && id==77);
    assert(knytos_pollset_cancel(set,1)==KNYTOS_INVALID);
    assert(knytos_pollset_wait(set,0,&output)==KNYTOS_INVALID);
    assert(knytos_pollset_destroy(set)==KNYTOS_INVALID);
    assert(knytos_pollset_interrupt(set,0)==KNYTOS_INVALID);
    assert(knytos_worker_event_wait(0)==KNYTOS_BUSY);
    assert(knytos_pollset_interrupt(set,1)==KNYTOS_OK);
}
int main(void) {
    assert(!blocks());
    erts_knytos_bootstrap_allocators();
    uint64_t before=blocks();
    assert(knytos_pollset_create(&set)==KNYTOS_OK && set && blocks()==before+1);
    uint64_t first=77;
    assert(knytos_pollset_timer(set,5000,&first)==KNYTOS_OK && first);
    if(CASE==209) {
        retained=blocks(); assert(atexit(finalizer)==0); return 0;
    }
    assert(knytos_event_wait(0)==KNYTOS_BUSY);
    struct knytos_pollset *second=set;
    assert(knytos_pollset_create(&second)==KNYTOS_BUSY && second==set);
    struct knytos_poll_result sentinel, output;
    memset(&sentinel,0xa5,sizeof(sentinel)); output=sentinel;
    assert(knytos_pollset_wait(set,-2,&output)==KNYTOS_INVALID && !memcmp(&output,&sentinel,sizeof(output)));
    assert(knytos_pollset_wait(set,0,&output)==KNYTOS_DEADLINE && !memcmp(&output,&sentinel,sizeof(output)));
    assert(knytos_thread_start(1,1,noise,NULL)==KNYTOS_OK);
    uint64_t start=now();
    assert(knytos_pollset_wait(set,30,&output)==KNYTOS_DEADLINE && !memcmp(&output,&sentinel,sizeof(output)));
    uint64_t elapsed=now()-start;
    assert(elapsed>=UINT64_C(30000000) && elapsed<UINT64_C(250000000));
    assert(knytos_thread_join(1)==KNYTOS_OK);
    assert(knytos_pollset_cancel(set,first)==KNYTOS_OK);
    assert(knytos_pollset_cancel(set,first)==KNYTOS_INVALID);
    uint64_t next=77;
    assert(knytos_pollset_timer(set,0,&next)==KNYTOS_OK && next!=first);
    assert(knytos_pollset_wait(set,1000,&output)==KNYTOS_OK && output.token==next && output.status==KNYTOS_OK && !output.reserved);
    assert(knytos_pollset_cancel(set,next)==KNYTOS_INVALID);
    uint64_t tokens[KNYTOS_POLLSET_CAPACITY];
    for(unsigned n=0;n<KNYTOS_POLLSET_CAPACITY;++n) assert(knytos_pollset_timer(set,5000,&tokens[n])==KNYTOS_OK);
    next=77;
    assert(knytos_pollset_timer(set,0,&next)==KNYTOS_BUSY && next==77);
    assert(knytos_pollset_cancel(set,first)==KNYTOS_INVALID);
    assert(knytos_pollset_timer(set,0,&next)==KNYTOS_BUSY && next==77);
    for(unsigned n=0;n<KNYTOS_POLLSET_CAPACITY;++n) assert(knytos_pollset_cancel(set,tokens[n])==KNYTOS_OK);
    assert(knytos_thread_start(1,1,interrupt,NULL)==KNYTOS_OK);
    output=sentinel;
    assert(knytos_pollset_wait(set,-1,&output)==KNYTOS_POLLSET_INTERRUPTED && !memcmp(&output,&sentinel,sizeof(output)));
    assert(knytos_thread_join(1)==KNYTOS_OK);
    assert(knytos_pollset_interrupt(set,0)==KNYTOS_OK);
    assert(knytos_pollset_wait(set,0,&output)==KNYTOS_DEADLINE && !memcmp(&output,&sentinel,sizeof(output)));
    assert(knytos_pollset_timer(set,5000,&next)==KNYTOS_OK);
    assert(knytos_pollset_destroy(set)==KNYTOS_OK && blocks()==before);
    /* Closing the lease permits a CQ wait; stale work generations may still
     * produce a hint. Neither outcome observes a timer or revives a token. */
    int status=knytos_event_wait(0);
    assert(status==KNYTOS_OK || status==KNYTOS_DEADLINE);
    assert(knytos_pollset_create(&set)==KNYTOS_OK);
    uint64_t fresh;
    assert(knytos_pollset_timer(set,0,&fresh)==KNYTOS_OK && fresh!=next && fresh!=first);
    assert(knytos_pollset_cancel(set,next)==KNYTOS_INVALID);
    assert(knytos_pollset_wait(set,1000,&output)==KNYTOS_OK && output.token==fresh && output.status==KNYTOS_OK);
    assert(knytos_pollset_destroy(set)==KNYTOS_OK && blocks()==before);
    log_record("ERTS POLLSET real timers fixed deadline interrupt exact tokens cancellation and CQ lease PASS");
    return 0;
}
