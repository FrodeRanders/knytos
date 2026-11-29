/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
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
#include "erl_thr_progress.h"
#include "erl_check_io.h"
#include "erts_poll_native.h"
#include "erts_alloc_bootstrap.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 210
#endif
_Static_assert(sizeof(ErtsSysFdType)==8,"native source tokens must not truncate");
#if defined(UNIX) || defined(__WIN32__) || defined(ERTS_SYS_CONTINOUS_FD_NUMBERS)
#error "Native check-I/O must use non-contiguous native sources"
#endif
#if ERTS_POLL_USE_SELECT || ERTS_POLL_USE_POLL || ERTS_POLL_USE_EPOLL || ERTS_POLL_USE_KQUEUE || ERTS_POLL_USE_DEVPOLL
#error "A foreign poll backend was selected"
#endif
static int armed;
static unsigned constructors, destroyed, reports;
static uint64_t retained;
static struct erts_poll_thread *thread;
static ethr_event go, ready;
static ErtsPollSet *set;
static struct erts_knytos_io_snapshot saved;
static char diagnostic[241];
static uint64_t blocks(void) {
    struct knytos_allocation_stats s; assert(knytos_allocation_stats(&s)==KNYTOS_OK); return s.blocks;
}
static void capture(void) {
    retained=blocks(); assert(erts_knytos_check_io_snapshot(&saved)==0);
}
int __real_ethr_mutex_init(ethr_mutex *);
int __wrap_ethr_mutex_init(ethr_mutex *);
int __real_ethr_mutex_destroy(ethr_mutex *);
int __wrap_ethr_mutex_destroy(ethr_mutex *);
int32_t __real_knytos_pollset_create(struct knytos_pollset **);
int32_t __wrap_knytos_pollset_create(struct knytos_pollset **);
int32_t __real_knytos_console_write(const void *,size_t);
int32_t __wrap_knytos_console_write(const void *,size_t);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
int __wrap_ethr_mutex_init(ethr_mutex *mutex) {
    if (armed && CASE==213 && constructors==3) {capture();return ENOMEM;}
    int status=__real_ethr_mutex_init(mutex);
    if (armed && !status) ++constructors;
    return status;
}
int __wrap_ethr_mutex_destroy(ethr_mutex *mutex) {
    if (armed) ++destroyed;
    return __real_ethr_mutex_destroy(mutex);
}
int32_t __wrap_knytos_pollset_create(struct knytos_pollset **output) {
    if (armed && CASE==214) {capture();return KNYTOS_UNAVAILABLE;}
    return __real_knytos_pollset_create(output);
}
int32_t __wrap_knytos_console_write(const void *p,size_t n) {
    if (n>=7 && !memcmp(p,"[erts] ",7)) {
        assert(n<=240);memcpy(diagnostic,p,n);diagnostic[n]=0;++reports;
    }
    return __real_knytos_console_write(p,n);
}
_Noreturn void __wrap_abort(void) {
    static int observing;
    if (observing++ || CASE==210) __real_abort();
    assert(reports==1 && !destroyed && blocks()==retained);
    struct erts_knytos_io_snapshot current;
    if(CASE!=212)
        assert(erts_knytos_check_io_snapshot(&current)==0 && !memcmp(&current,&saved,sizeof(current)));
    if (CASE==213) assert(constructors==3 && saved.phase==1 && saved.prepared_driver_locks==3);
    else if(CASE==214) assert(!constructors && saved.phase==1);
    else if(CASE==215) assert(!constructors && !saved.phase);
    else assert(saved.phase==2 && saved.prepared_driver_locks==128);
    assert(strstr(diagnostic,CASE==213 ? "function=initialize mutex" : CASE==214 ? "function=prepare native pollset" : CASE==216 ? "function=dispatch native check I/O" : "function=initialize native check I/O"));
    static const char message[]="ERTS CHECK IO terminal rejection retains complete common graph and original backing PASS\n";
    assert(__real_knytos_console_write(message,sizeof(message)-1)==KNYTOS_OK);
    __real_abort();
}
static void finalizer(void) {
    static const char m[]="ERTS CHECK IO unexpected finalizer\n";
    __real_knytos_console_write(m,sizeof(m)-1);
}
static void *interrupt(void *unused) {
    (void)unused;
    if(CASE==212) {
        ethr_event_set(&ready);assert(ethr_event_wait(&go)==0);
        erts_knytos_init_check_io();__real_abort();
    }
    /* Borrow the actual common poll-thread record through exact join. */
    erts_check_io_interrupt(thread,1);
    return NULL;
}
static void log_record(const char *message) {
    uint32_t truncated=77;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.io",7,message,strlen(message),&truncated)==KNYTOS_OK && !truncated);
}
static void select_in(ErtsSysFdType token, ErtsPollOp op) {
    int wake=1;assert(erts_poll_control(set,token,op,ERTS_POLL_EV_IN,&wake)==ERTS_POLL_EV_IN && !wake);
}
static void remove_interest(ErtsSysFdType token) {
    int wake=1;assert(erts_poll_control(set,token,ERTS_POLL_OP_DEL,0,&wake)==0 && !wake);
}
int main(void) {
    assert(!blocks());
    if(CASE!=210) assert(atexit(finalizer)==0);
    erts_knytos_bootstrap_allocators();
    armed=1;
    if(CASE==215) {
        char *args[]={"beam.knytos","-IOt","2","-IOp","1","-IOs","false",NULL};
        int argc=7;capture();erts_init_check_io(&argc,args);__real_abort();
    }
    erts_knytos_init_check_io();
    /* 128 driver stripes, one mutex-backed preallocation spinlock, 16 hash stripes. */
    assert(constructors==145 && !destroyed && erts_knytos_check_io_ready());
    assert(erts_knytos_check_io_snapshot(&saved)==0 && saved.phase==2 && saved.prepared_driver_locks==128);
    assert(saved.registry_objects==0 && saved.registry_slots==1024 && saved.pollsets==1 && saved.poll_threads==1);
    if(CASE==211) {capture();erts_knytos_init_check_io();__real_abort();}
    if(CASE==216) {
        set=erts_knytos_check_io_pollset();thread=erts_create_pollset_thread(0,NULL);
        ErtsSysFdType pending;assert(erts_knytos_poll_timer(set,5000,&pending)==0);
        capture();erts_check_io(thread,ERTS_POLL_INF_TIMEOUT,true);__real_abort();
    }
    armed=0;
    ethr_late_init_data late=ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads=1;late.reader_groups=1;
    assert(ethr_late_init(&late)==0);erts_errno_late_init();
    if(CASE==212) {
        assert(ethr_event_init(&go)==0 && ethr_event_init(&ready)==0);
        ethr_tid id;assert(ethr_thr_create(&id,interrupt,NULL,NULL)==0);
        assert(ethr_event_wait(&ready)==0);capture();destroyed=0;armed=1;ethr_event_set(&go);
        void *result; (void)ethr_thr_join(id,&result);__real_abort();
    }
    /* Later ethread/errno preparation is distinct from the common init count. */
    set=erts_knytos_check_io_pollset();assert(set && erts_check_io_max_files()==8);
    thread=erts_create_pollset_thread(0,NULL);assert(thread);
    ErtsPollInfo info;erts_poll_info(set,&info);
    assert(!strcmp(info.primary,"knytos") && !info.poll_set_size && !info.active_fds && info.max_fds==8 && info.poll_threads==1);
    assert(info.memory_size>knytos_pollset_storage_size());
    ErtsPollResFd events[8], original[8];memset(events,0xa5,sizeof(events));memcpy(original,events,sizeof(events));
    int length=8;
    assert(erts_poll_wait(set,events,&length,NULL,123)==ENOTSUP && length==8 && !memcmp(events,original,sizeof(events)));
    ErtsPollEvents debug[8];erts_poll_get_selected_events(set,debug,8);
    for(unsigned n=0;n<8;++n) assert(debug[n]==ERTS_POLL_EV_NONE);
    ErtsSysFdType hidden, visible;
    assert(erts_knytos_poll_timer(set,0,&hidden)==0);
    assert(erts_knytos_poll_timer(set,0,&visible)==0 && visible!=hidden);
    select_in(visible,ERTS_POLL_OP_ADD);
    length=1;assert(erts_poll_wait(set,events,&length,NULL,ERTS_POLL_INF_TIMEOUT)==0 && length==1);
    assert(ERTS_POLL_RES_GET_FD(&events[0])==visible && ERTS_POLL_RES_GET_EVTS(&events[0])==ERTS_POLL_EV_IN);
    struct knytos_poll_result result;
    assert(erts_knytos_poll_result(set,visible,&result)==0 && result.token==visible && result.status==KNYTOS_OK);
    /* The unselected completed source survived; one-shot interest is separate
     * from stable terminal data, and rearming never resubmits either timer. */
    select_in(hidden,ERTS_POLL_OP_ADD);select_in(visible,ERTS_POLL_OP_MOD);
    length=8;assert(erts_poll_wait(set,events,&length,NULL,ERTS_POLL_NO_TIMEOUT)==0 && length>=1);
    unsigned seen=0;
    for(int n=0;n<length;++n) seen|=ERTS_POLL_RES_GET_FD(&events[n])==hidden ? 1 : ERTS_POLL_RES_GET_FD(&events[n])==visible ? 2 : 0;
    if(seen!=3) {length=8;assert(erts_poll_wait(set,events,&length,NULL,ERTS_POLL_INF_TIMEOUT)==0);for(int n=0;n<length;++n) seen|=ERTS_POLL_RES_GET_FD(&events[n])==hidden ? 1 : ERTS_POLL_RES_GET_FD(&events[n])==visible ? 2 : 0;}
    assert(seen==3);
    length=8;assert(erts_poll_wait(set,events,&length,NULL,ERTS_POLL_NO_TIMEOUT)==ETIMEDOUT && !length);
    assert(erts_knytos_poll_source_close(set,hidden)==EBUSY);
    remove_interest(hidden);remove_interest(visible);
    assert(erts_knytos_poll_source_close(set,hidden)==0 && erts_knytos_poll_source_close(set,visible)==0);
    int wake=1;assert(erts_poll_control(set,hidden,ERTS_POLL_OP_ADD,ERTS_POLL_EV_IN,&wake)==ERTS_POLL_EV_NVAL && wake==1);
    ErtsSysFdType pending;
    assert(erts_knytos_poll_timer(set,5000,&pending)==0 && pending!=hidden);
    select_in(pending,ERTS_POLL_OP_ADD);remove_interest(pending);
    assert(erts_knytos_poll_result(set,pending,&result)==EAGAIN);
    select_in(pending,ERTS_POLL_OP_ADD);
    /* DEL retained the accepted timer; explicit source close alone cancels. */
    remove_interest(pending);assert(erts_knytos_poll_source_close(set,pending)==0);
    ErtsSysFdType tokens[8];
    for(unsigned n=0;n<8;++n) assert(erts_knytos_poll_timer(set,5000,&tokens[n])==0);
    ErtsSysFdType unchanged=UINT64_MAX;
    assert(erts_knytos_poll_timer(set,0,&unchanged)==ENOSPC && unchanged==UINT64_MAX);
    for(unsigned n=0;n<8;++n) assert(erts_knytos_poll_source_close(set,tokens[n])==0);
    ethr_tid id;assert(ethr_thr_create(&id,interrupt,NULL,NULL)==0);
    length=8;assert(erts_poll_wait(set,events,&length,NULL,ERTS_POLL_INF_TIMEOUT)==EINTR && !length);
    void *joined;assert(ethr_thr_join(id,&joined)==0 && !joined);
    erts_check_io_interrupt(thread,0);
    /* Interrupt association is the actual common record, not the older
     * standalone event holder. No fake managed participant is registered. */
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0);
    assert(erts_knytos_poll_timer(set,5000,&pending)==0);
    assert(erts_knytos_poll_close(set)==0 && erts_knytos_poll_close(set)==EINVAL);
    log_record("ERTS CHECK IO real common init native one-shot poll interest retained timers exact joins and terminal stop PASS");
    return 0;
}
