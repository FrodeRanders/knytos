/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "knytos.h"
#include "erts_wait_probe.h"

static pthread_t main_thread;
static bool startup=true;
static _Atomic unsigned finished;
static unsigned long long seq,total,request,rounded,actual,maximum;
static unsigned n,lost,deadlines,ready,early;
static int log_error;
static uint32_t log_truncated;

bool knytos_thread_is_startup(void)
{ return startup && pthread_equal(pthread_self(),main_thread); }
int32_t knytos_log_event(uint32_t level,const void *id,size_t id_len,
                       const void *body,size_t length,uint32_t *truncated)
{
    assert(knytos_thread_is_startup());
    assert(level==KNYTOS_LOG_EVENT_INFO && id_len==9 && !memcmp(id,"erts.wait",9));
    assert(length<240);char text[240];memcpy(text,body,length);text[length]=0;
    int fields=sscanf(text,"BEAM wait seq=%llu total=%llu n=%u lost=%u deadlines=%u ready=%u req_ns=%llu round_ns=%llu actual_ns=%llu max_ns=%llu early=%u",
        &seq,&total,&n,&lost,&deadlines,&ready,&request,&rounded,&actual,&maximum,&early);
    assert(fields==11 && total<=KNYTOS_WAIT_PROBE_LIMIT && n+lost==(total<128 ? total : 128));
    assert(deadlines+ready==n && early<=deadlines);
    *truncated=log_truncated;return log_error;
}
static void report(void) { assert(knytos_erts_wait_probe_report(7)==KNYTOS_OK && seq==7); }
static void *writer(void *argument)
{
    uint64_t value=1000000+111*(uintptr_t)argument;
    for (unsigned i=0;i<20000;++i)
        assert(knytos_erts_wait_probe_record(value,2,value*2,KNYTOS_DEADLINE)==KNYTOS_OK);
    atomic_fetch_add(&finished,1);return NULL;
}
int main(int argc,char **argv)
{
    assert(argc==2);main_thread=pthread_self();int mode=atoi(argv[1]);
    if (mode==0) {
        report();assert(total==0 && n==0 && actual==0);
        assert(knytos_erts_wait_probe_record(0,0,0,KNYTOS_OK)==KNYTOS_INVALID);
        assert(knytos_erts_wait_probe_record(10000001,11,0,KNYTOS_OK)==KNYTOS_INVALID);
        assert(knytos_erts_wait_probe_record(1500001,1,0,KNYTOS_OK)==KNYTOS_INVALID);
        assert(knytos_erts_wait_probe_record(1000000,1,0,KNYTOS_BUSY)==KNYTOS_INVALID);
        startup=false;assert(knytos_erts_wait_probe_report(7)==KNYTOS_INVALID);startup=true;
        report();assert(total==0);
    } else if (mode==1) {
        assert(knytos_erts_wait_probe_record(1500001,2,2500000,KNYTOS_DEADLINE)==KNYTOS_OK);
        assert(knytos_erts_wait_probe_record(2000000,2,2300000,KNYTOS_DEADLINE)==KNYTOS_OK);
        assert(knytos_erts_wait_probe_record(1000000,1,100000,KNYTOS_OK)==KNYTOS_OK);
        report();assert(total==3 && n==3 && deadlines==2 && ready==1);
        assert(request==3500001 && rounded==4000000 && actual==4800000 && maximum==2500000 && early==0);
    } else if (mode==2 || mode==3) {
        unsigned count=mode==2 ? 512 : KNYTOS_WAIT_PROBE_LIMIT+1000;
        for (unsigned i=0;i<count;++i)
            assert(knytos_erts_wait_probe_record(1500000,2,3000000,KNYTOS_DEADLINE)==KNYTOS_OK);
        report();assert(total==(mode==2 ? 512 : KNYTOS_WAIT_PROBE_LIMIT));
        assert(deadlines==n && request==n*UINT64_C(1500000));
        assert(rounded==n*UINT64_C(2000000) && actual==n*UINT64_C(3000000));
        assert(knytos_erts_wait_probe_accepting()==(mode==2));
    } else if (mode==4) {
        pthread_t threads[4];
        for (uintptr_t i=0;i<4;++i) assert(!pthread_create(&threads[i],NULL,writer,(void *)(i+1)));
        do {
            report();assert(deadlines==n && !ready && !early);
            assert(actual==request*2 && rounded==deadlines*UINT64_C(2000000));
        } while (atomic_load(&finished)!=4);
        for (unsigned i=0;i<4;++i) assert(!pthread_join(threads[i],NULL));
        report();assert(total==KNYTOS_WAIT_PROBE_LIMIT);
    } else if (mode==5) {
        assert(knytos_erts_wait_probe_record(1000000,1,999999,KNYTOS_DEADLINE)==KNYTOS_OK);
        report();assert(early==1); /* preserve evidence; do not repair a duration */
    } else if (mode==6) {
        assert(knytos_erts_wait_probe_record(1000000,1,UINT64_MAX,KNYTOS_DEADLINE)==KNYTOS_OK);
        assert(knytos_erts_wait_probe_record(1000000,1,1,KNYTOS_DEADLINE)==KNYTOS_OK);
        assert(knytos_erts_wait_probe_report(7)==KNYTOS_OVERFLOW);
    } else if (mode==7 || mode==8) {
        log_error=mode==7 ? KNYTOS_UNAVAILABLE : KNYTOS_OK;log_truncated=mode==8;
        assert(knytos_erts_wait_probe_report(7)==(mode==7 ? KNYTOS_UNAVAILABLE : KNYTOS_OVERFLOW));
    } else abort();
    return 0;
}
