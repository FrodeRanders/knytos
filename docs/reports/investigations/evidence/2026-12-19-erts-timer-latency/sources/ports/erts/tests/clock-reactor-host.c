/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include "erts_system_time.h"
#include "erts_clock_reactor.h"
#define INTERVAL UINT64_C(1250000000)
static uint64_t now = UINT64_C(100000000000);
static unsigned queries, publications, logs, busy, clock_reads;
static uint64_t query_duration;
static char last_log[160];
static int clock_error, query_error, publish_error, log_error;
static bool startup = true;
static bool reverse_query;
static struct knytos_realtime_sample accepted, prepared;
bool knytos_thread_is_startup(void) { return startup; }
int32_t knytos_clock_monotonic_ns(uint64_t *out)
{ ++clock_reads;if (clock_error) return clock_error; *out=now; return KNYTOS_OK; }
int32_t knytos_clock_realtime_sample(struct knytos_realtime_sample *out)
{
    ++queries;
    if (query_error) return query_error;
    now+=query_duration;
    if (reverse_query) --now;
    prepared=(struct knytos_realtime_sample){.utc_ns=1000000000+queries,
        .monotonic_ticks=now-10000000,.counter_frequency_hz=1000000000,
        .drift_ppb=-100,.last_sync_age_ms=123,.uncertainty_ms=9};
    *out=prepared;return KNYTOS_OK;
}
int knytos_erts_clock_publish(const struct knytos_realtime_sample *sample,uint64_t age)
{
    ++publications;
    assert(age==5000000000 && !memcmp(sample,&prepared,sizeof(prepared)));
    if (busy) { --busy;return KNYTOS_BUSY; }
    if (publish_error) return publish_error;
    accepted=*sample;return KNYTOS_OK;
}
int32_t knytos_log_event(uint32_t level,const void *id,size_t id_len,
                       const void *body,size_t length,uint32_t *truncated)
{
    assert(level==KNYTOS_LOG_EVENT_INFO && id_len==9 && !memcmp(id,"erts.time",9));
    assert(length>0 && length<160 && !memcmp(body,"BEAM clock refresh sequence=",28));
    memcpy(last_log,body,length);last_log[length]=0;
#ifndef ERTS_KNYTOS_CLOCK_DIAGNOSTICS
    assert(strstr(last_log," query_ns=")==NULL);
#endif
    ++logs;
    if (log_error) return log_error;
    *truncated=0;return KNYTOS_OK;
}
static void start(void)
{ assert(knytos_erts_clock_reactor_start(5000000000,INTERVAL)==KNYTOS_OK); }
int main(int argc,char **argv)
{
    assert(argc==2);int mode=atoi(argv[1]);int64_t result=99;
    if (mode==0) {
        startup=false;
        assert(knytos_erts_clock_reactor_start(5000000000,INTERVAL)==KNYTOS_INVALID);
        startup=true;
        assert(knytos_erts_clock_reactor_start(3000000000,INTERVAL)==KNYTOS_INVALID);
        start();
        assert(knytos_erts_clock_reactor_start(5000000000,INTERVAL)==KNYTOS_INVALID);
        assert(knytos_erts_clock_reactor_timeout(-1,&result)==KNYTOS_OK && result==1250);
        assert(knytos_erts_clock_reactor_timeout(100,&result)==KNYTOS_OK && result==100);
        assert(knytos_erts_clock_reactor_timeout(0,&result)==KNYTOS_OK && result==0);
        assert(knytos_erts_clock_reactor_timeout(-2,&result)==KNYTOS_INVALID && result==0);
        now+=INTERVAL-1;
        assert(knytos_erts_clock_reactor_step()==KNYTOS_OK && queries==1);
        assert(knytos_erts_clock_reactor_timeout(-1,&result)==KNYTOS_OK && result==1);
        ++now;assert(knytos_erts_clock_reactor_step()==KNYTOS_OK && queries==2 && logs==2);
    } else if (mode==1 || mode==2) {
        start();now+=INTERVAL;busy=mode==1 ? 3 : 4;
        struct knytos_realtime_sample old=accepted;
        for (unsigned n=0;n<4;++n) {
            int expected=mode==2 && n==3 ? KNYTOS_BUSY : KNYTOS_OK;
            assert(knytos_erts_clock_reactor_step()==expected);
            assert(queries==2 && publications==n+2);
            if (n<3) {
                assert(!memcmp(&accepted,&old,sizeof(old)));
                assert(knytos_erts_clock_reactor_timeout(-1,&result)==KNYTOS_OK && result==313);
                assert(knytos_erts_clock_reactor_step()==KNYTOS_OK && publications==n+2);
                now+=INTERVAL/4;
            }
        }
        if (mode==1) assert(logs==2 && accepted.monotonic_ticks==old.monotonic_ticks+INTERVAL);
        else {
            assert(logs==1 && !memcmp(&accepted,&old,sizeof(old)));
            assert(knytos_erts_clock_reactor_step()==KNYTOS_INVALID && queries==2);
        }
    } else if (mode==10) {
#ifdef ERTS_KNYTOS_CLOCK_DIAGNOSTICS
        query_duration=7654321;start();
        assert(clock_reads==2);
        assert(strstr(last_log," query_ns=7654321")!=NULL);
        now+=INTERVAL;busy=1;
        assert(knytos_erts_clock_reactor_step()==KNYTOS_OK && queries==2 && logs==1);
        assert(clock_reads==4);
        query_duration=12345678;now+=INTERVAL/4;
        assert(knytos_erts_clock_reactor_step()==KNYTOS_OK && queries==2 && logs==2);
        assert(clock_reads==6);
        assert(strstr(last_log,"attempts=2")!=NULL);
        assert(strstr(last_log," query_ns=7654321")!=NULL);
#else
        abort();
#endif
    } else if (mode==11) {
#ifdef ERTS_KNYTOS_CLOCK_DIAGNOSTICS
        reverse_query=true;
        assert(knytos_erts_clock_reactor_start(5000000000,INTERVAL)==KNYTOS_INVALID);
        assert(queries==1 && publications==0 && logs==0);
        assert(knytos_erts_clock_reactor_step()==KNYTOS_INVALID && queries==1);
#else
        abort();
#endif
    } else {
        start();now+=INTERVAL;
        int expected;
        switch (mode) {
        case 3: query_error=KNYTOS_WAIT_REJECTED;expected=query_error;break;
        case 4: query_error=KNYTOS_UNAVAILABLE;expected=query_error;break;
        case 5: publish_error=KNYTOS_DEADLINE;expected=publish_error;break;
        case 6:
            clock_error=KNYTOS_UNAVAILABLE;
            assert(knytos_erts_clock_reactor_timeout(-1,&result)==clock_error && result==99);
            expected=clock_error;break;
        case 7: log_error=KNYTOS_UNAVAILABLE;expected=log_error;break;
        case 8: now=UINT64_MAX;expected=KNYTOS_OVERFLOW;break;
        case 9: query_error=KNYTOS_BUSY;expected=query_error;break;
        default:abort();
        }
        assert(knytos_erts_clock_reactor_step()==expected);
        unsigned before=queries;
        assert(knytos_erts_clock_reactor_step()==KNYTOS_INVALID && queries==before);
        assert(knytos_erts_clock_reactor_timeout(-1,&result)==KNYTOS_INVALID && result==99);
    }
    return 0;
}
