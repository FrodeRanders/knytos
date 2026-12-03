/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "knytos.h"
#include "config.h"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
#include "sys.h"
#include "global.h"
#include "erl_vm.h"
#include "beam_load.h"
#include "beam_catches.h"
#include "erl_io_queue.h"
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_scheduler_layout.h"
#include "erts_post_scheduler.h"
#include "erts_code_foundation.h"
#include "erts_atom_core.h"
#include "erts_table_core.h"
#include "erts_bif_core.h"
#include "erts_code_storage.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 433
#endif
#define TRACKED 128
static struct {
    int argc,armed,fail_tmp,fail_binary,tmp_calls,binary_calls,failed,expect_terminal;
    struct {void *pointer;ErtsAlcType_t type;int active;} allocations[TRACKED];
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct erts_knytos_bif_snapshot bifs;
    struct erts_knytos_atom_snapshot atoms;
    struct erts_knytos_foundation_snapshot foundation;
    struct erts_knytos_table_snapshot tables;
    struct erts_knytos_progress_snapshot progress;
    struct erts_knytos_code_snapshot code;
    struct erts_knytos_post_snapshot post;
    struct erts_knytos_scheduler_snapshot layout;
    struct erts_knytos_code_storage_snapshot storage;
    ErtsIOQueue q,saved_q;Binary *source;
    ErtsIOVec input,saved_input;
    SysIOVec iov[8],saved_iov[8];ErtsIOQBinary *binv[8],*saved_binv[8];
    byte raw[8][4],expected[2048];Uint expected_size;
    ErtsPollSet *set;ErtsSysFdType timer;
    ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
} experiment;
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void __real_erts_sys_free(ErtsAlcType_t,void*,void*);
void __wrap_erts_sys_free(ErtsAlcType_t,void*,void*);
void __real_erts_alcu_free_ts(ErtsAlcType_t,void*,void*);
void __wrap_erts_alcu_free_ts(ErtsAlcType_t,void*,void*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int tracked_type(ErtsAlcType_t type)
{return type==ERTS_ALC_T_TMP || type==ERTS_ALC_T_BINARY || type==ERTS_ALC_T_DRV_BINARY;}
static int reject_allocation(ErtsAlcType_t type)
{
    if(!experiment.armed)return 0;
    if(type==ERTS_ALC_T_TMP && ++experiment.tmp_calls==experiment.fail_tmp) {++experiment.failed;return 1;}
    if((type==ERTS_ALC_T_BINARY || type==ERTS_ALC_T_DRV_BINARY)
       && ++experiment.binary_calls==experiment.fail_binary) {++experiment.failed;return 1;}
    return 0;
}
static void observe_allocation(ErtsAlcType_t type,void *pointer)
{
    if(!experiment.armed || !pointer || !tracked_type(type))return;
    for(unsigned i=0;i<TRACKED;++i)if(!experiment.allocations[i].active) {
        experiment.allocations[i].pointer=pointer;experiment.allocations[i].type=type;experiment.allocations[i].active=1;return;
    }
    assert(0);
}
static void observe_release(ErtsAlcType_t type,void *pointer)
{
    for(unsigned i=0;i<TRACKED;++i)if(experiment.allocations[i].active
        && experiment.allocations[i].pointer==pointer && experiment.allocations[i].type==type) {
        experiment.allocations[i].active=0;return;
    }
}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint size)
{
    if(reject_allocation(type))return NULL;
    void *p=__real_erts_sys_alloc(type,extra,size);observe_allocation(type,p);return p;
}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint size)
{
    if(reject_allocation(type))return NULL;
    void *p=__real_erts_alcu_alloc_ts(type,extra,size);observe_allocation(type,p);return p;
}
void __wrap_erts_sys_free(ErtsAlcType_t type,void *extra,void *pointer)
{observe_release(type,pointer);__real_erts_sys_free(type,extra,pointer);}
void __wrap_erts_alcu_free_ts(ErtsAlcType_t type,void *extra,void *pointer)
{observe_release(type,pointer);__real_erts_alcu_free_ts(type,extra,pointer);}
static unsigned active_allocations(void)
{unsigned n=0;for(unsigned i=0;i<TRACKED;++i)n+=experiment.allocations[i].active;return n;}
static Binary *binary_view(ErtsIOQBinary *b)
{return experiment.q.driver ? ErlDrvBinary2Binary(&b->driver) : &b->nif;}
static ErtsIOQBinary *source_view(void)
{return experiment.q.driver ? (ErtsIOQBinary*)Binary2ErlDrvBinary(experiment.source) : (ErtsIOQBinary*)experiment.source;}
static void verify_queue(void)
{
    ErtsIOVec view;int count=-1;Uint used=0;Binary *seen[64];unsigned refs[64]={0},unique=0;
    assert(erts_ioq_size(&experiment.q)==experiment.expected_size);
    assert(erts_ioq_peekqv(&experiment.q,&view)==experiment.expected_size);
    SysIOVec *iov=erts_ioq_peekq(&experiment.q,&count);assert(count==view.common.vsize && count<64);
    if(!count)assert(!iov && !view.common.iov && !view.common.binv);
    else assert(iov==view.common.iov && view.common.binv==experiment.q.b_head);
    seen[unique]=experiment.source;refs[unique++]=1;
    for(int i=0;i<count;++i) {
        assert(view.common.binv[i] && iov[i].iov_len>0);Binary *b=binary_view(view.common.binv[i]);
        assert(b->intern.flags==(experiment.q.driver ? BIN_FLAG_DRV : 0));
        UWord address=(UWord)iov[i].iov_base,start=(UWord)b->orig_bytes;
        assert(b->orig_size>=0 && address>=start && iov[i].iov_len<=(Uint)b->orig_size && address-start<=(Uint)b->orig_size-iov[i].iov_len);
        assert(used+iov[i].iov_len<=experiment.expected_size);
        assert(!memcmp(iov[i].iov_base,experiment.expected+used,iov[i].iov_len));used+=iov[i].iov_len;
        unsigned j;for(j=0;j<unique && seen[j]!=b;++j){}if(j==unique){assert(unique<64);seen[unique++]=b;}++refs[j];
    }
    assert(used==experiment.expected_size);
    for(unsigned i=0;i<unique;++i)assert(erts_refc_read(&seen[i]->intern.refc,1)==(erts_aint_t)refs[i]);
}
static void save_input(void)
{
    experiment.saved_input=experiment.input;memcpy(experiment.saved_iov,experiment.iov,sizeof(experiment.iov));
    memcpy(experiment.saved_binv,experiment.binv,sizeof(experiment.binv));experiment.saved_q=experiment.q;
}
static void input_unchanged(void)
{
    assert(!memcmp(&experiment.input,&experiment.saved_input,sizeof(experiment.input)));
    assert(!memcmp(experiment.iov,experiment.saved_iov,sizeof(experiment.iov)));
    assert(!memcmp(experiment.binv,experiment.saved_binv,sizeof(experiment.binv)));
}
static void make_request(int copied,unsigned n)
{
    memset(&experiment.input,0,sizeof(experiment.input));memset(experiment.iov,0,sizeof(experiment.iov));memset(experiment.binv,0,sizeof(experiment.binv));
    assert(n<=8);for(unsigned i=0;i<n;++i) {
        experiment.raw[i][0]=(byte)('K'+i);experiment.raw[i][1]=(byte)('k'+i);
        experiment.iov[i].iov_base=copied ? (void*)experiment.raw[i] : (void*)(experiment.source->orig_bytes+16+2*i);
        experiment.iov[i].iov_len=2;experiment.binv[i]=copied ? NULL : source_view();
    }
    experiment.input.common.vsize=n;experiment.input.common.size=n*2;
    experiment.input.common.iov=experiment.iov;experiment.input.common.binv=experiment.binv;
}
static void accepted_bytes(const byte *bytes,Uint n,int tail)
{
    assert(experiment.expected_size+n<=sizeof(experiment.expected));
    if(tail)memcpy(experiment.expected+experiment.expected_size,bytes,n);
    else {memmove(experiment.expected+n,experiment.expected,experiment.expected_size);memcpy(experiment.expected,bytes,n);}
    experiment.expected_size+=n;
}
static int submit(int tail,Uint skip)
{
    byte bytes[64];Uint n=0;
    for(int i=0;i<experiment.input.common.vsize;++i){Uint len=experiment.iov[i].iov_len;assert(n+len<=sizeof(bytes));if(len)memcpy(bytes+n,experiment.iov[i].iov_base,len);n+=len;}
    assert(skip<=n);save_input();
    int status=tail ? erts_ioq_enqv(&experiment.q,&experiment.input,skip) : erts_ioq_pushqv(&experiment.q,&experiment.input,skip);
    input_unchanged();
    if(!status)accepted_bytes(bytes+skip,n-skip,tail);
    else {assert(status==-1 && !memcmp(&experiment.q,&experiment.saved_q,sizeof(experiment.q)));assert(!active_allocations());}
    verify_queue();return status;
}
static void drain(Uint size)
{
    assert(size<=experiment.expected_size && erts_ioq_deq(&experiment.q,size)==0);
    memmove(experiment.expected,experiment.expected+size,experiment.expected_size-size);experiment.expected_size-=size;verify_queue();
}
static void begin_mode(int driver)
{
    assert(!experiment.source && !active_allocations());experiment.armed=0;experiment.failed=experiment.tmp_calls=experiment.binary_calls=0;
    memset(&experiment.q,0,sizeof(experiment.q));erts_ioq_init(&experiment.q,ERTS_ALC_T_TMP,driver);
    if(driver){ErlDrvBinary *b=driver_alloc_binary(64);assert(b);experiment.source=ErlDrvBinary2Binary(b);}
    else experiment.source=erts_bin_nrml_alloc(64);
    for(unsigned i=0;i<64;++i)experiment.source->orig_bytes[i]=(char)('a'+i%26);
    experiment.expected_size=0;make_request(0,4);
    for(unsigned i=0;i<4;++i)experiment.iov[i].iov_base=experiment.source->orig_bytes+2*i;
    assert(submit(1,0)==0);assert(experiment.q.v_start==experiment.q.v_small);
}
static void finish_mode(void)
{
    drain(experiment.expected_size);
    if(experiment.q.v_start!=experiment.q.v_small)assert(active_allocations()>=2);
    erts_ioq_clear(&experiment.q);assert(!experiment.q.v_start && !experiment.q.b_start && !active_allocations());
    assert(erts_ioq_enqv(&experiment.q,&experiment.input,0)==-1);
    assert(erts_refc_read(&experiment.source->intern.refc,1)==1);erts_bin_release(experiment.source);experiment.source=NULL;
    experiment.armed=0;
}
static void unchanged(void)
{
    struct erts_knytos_code_storage_snapshot storage;assert(erts_knytos_code_storage_snapshot(&storage)==0 && !memcmp(&storage,&experiment.storage,sizeof(storage)));
    struct erts_knytos_bif_snapshot b;assert(erts_knytos_bif_core_snapshot(&b)==0 && !memcmp(&b,&experiment.bifs,sizeof(b)));
    struct erts_knytos_atom_snapshot a;assert(erts_knytos_atom_core_snapshot(&a)==0 && !memcmp(&a,&experiment.atoms,sizeof(a)));
    struct erts_knytos_foundation_snapshot f;assert(erts_knytos_foundation_snapshot(&f)==0 && !memcmp(&f,&experiment.foundation,sizeof(f)));
    struct erts_knytos_table_snapshot t;assert(erts_knytos_table_core_snapshot(&t)==0 && !memcmp(&t,&experiment.tables,sizeof(t)));
    struct erts_knytos_progress_snapshot p;assert(erts_knytos_progress_snapshot(&p)==0 && !memcmp(&p,&experiment.progress,sizeof(p)));
    struct erts_knytos_scheduler_snapshot l;assert(erts_knytos_scheduler_snapshot(&l)==0 && !memcmp(&l,&experiment.layout,sizeof(l)));
    struct erts_knytos_post_snapshot post;assert(erts_knytos_post_scheduler_snapshot(&post)==0 && !memcmp(&post,&experiment.post,sizeof(post)));
    struct erts_knytos_code_snapshot c;assert(erts_knytos_code_foundation_snapshot(&c)==0 && !memcmp(&c,&experiment.code,sizeof(c)));
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE!=448 || !experiment.expect_terminal)__real_abort();
    assert(!knytos_thread_is_startup() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    verify_queue();assert(active_allocations()==4 && experiment.expected_size==12);
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==EINVAL);
    static const char message[]="ERTS IO QUEUE terminal worker retains accepted queue buffers binary references input borrows join owner and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS IO QUEUE unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void rejected_case(void)
{
    int tail=!(CASE==436 || CASE==437 || CASE==439 || CASE==442 || CASE==443 || CASE==445);
    int copied=CASE>=438;unsigned n=(CASE==438 || CASE==439) ? 6 : 2;
    make_request(copied,n);experiment.tmp_calls=experiment.binary_calls=experiment.failed=0;
    experiment.fail_tmp=(CASE==434 || CASE==436 || CASE==438 || CASE==439 || CASE==444) ? 1 :
                        (CASE==435 || CASE==437 || CASE==445) ? 2 : 0;
    experiment.fail_binary=(CASE==440 || CASE==442) ? 1 : (CASE==441 || CASE==443 || CASE==447) ? 2 : 0;
    experiment.armed=1;assert(submit(tail,0)==-1 && experiment.failed==1);
    experiment.fail_tmp=experiment.fail_binary=0;assert(submit(tail,0)==0);
}
static void bad_inputs(void)
{
    make_request(1,2);save_input();experiment.armed=1;
    assert(erts_ioq_enqv(NULL,&experiment.input,0)==-1);
    assert(erts_ioq_pushqv(&experiment.q,NULL,0)==-1);
    assert(erts_ioq_enqv(&experiment.q,&experiment.input,5)==-1);input_unchanged();
    experiment.input.common.size=3;assert(erts_ioq_enqv(&experiment.q,&experiment.input,0)==-1);
    experiment.input.common.size=4;experiment.input.common.vsize=-1;assert(erts_ioq_pushqv(&experiment.q,&experiment.input,0)==-1);
    experiment.input.common.vsize=2;experiment.iov[0].iov_base=NULL;assert(erts_ioq_enqv(&experiment.q,&experiment.input,0)==-1);
    make_request(0,2);experiment.iov[0].iov_base=experiment.source->orig_bytes+63;assert(erts_ioq_enqv(&experiment.q,&experiment.input,0)==-1);
    make_request(1,2);experiment.q.size=(Uint)-1;assert(erts_ioq_pushqv(&experiment.q,&experiment.input,0)==-1);experiment.q.size=8;
    assert(!memcmp(&experiment.q,&experiment.saved_q,sizeof(experiment.q)) && !active_allocations());verify_queue();
}
static void regular(void)
{
    experiment.armed=1;experiment.fail_tmp=experiment.fail_binary=0;
    make_request(1,2);assert(submit(1,1)==0);
    make_request(0,2);assert(submit(0,1)==0);drain(3);
    make_request(0,1);assert(submit(1,0)==0);
    make_request(1,2);assert(submit(0,0)==0);
    for(int tail=1;tail>=0;--tail) {
        ErtsIOVec alias;byte bytes[2048];Uint n=experiment.expected_size;memcpy(bytes,experiment.expected,n);
        assert(erts_ioq_peekqv(&experiment.q,&alias)==n);
        assert((tail ? erts_ioq_enqv(&experiment.q,&alias,0) : erts_ioq_pushqv(&experiment.q,&alias,0))==0);
        /* The old peek vectors expire at mutation. Reobserve through the owner. */
        accepted_bytes(bytes,n,tail);verify_queue();
    }
    make_request(1,5);experiment.iov[0].iov_len=experiment.iov[2].iov_len=experiment.iov[4].iov_len=0;
    experiment.input.common.size=4;assert(submit(1,0)==0);assert(submit(0,4)==0);
    assert(erts_ioq_deq(&experiment.q,experiment.expected_size+1)==-1);verify_queue();drain(1);
}
static void *worker(void *payload)
{
    if(CASE==448)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    if(CASE==447)rejected_case();
    else {make_request(1,2);experiment.armed=1;assert(submit(1,0)==0);}
    if(CASE==448){experiment.expect_terminal=1;abort();}
    return payload;
}
static void run_worker(void)
{
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);verify_queue();
}
static void uncorrected_prepend(void)
{
    begin_mode(0);drain(2);experiment.q.v_small[0].iov_base=NULL;
    make_request(1,1);assert(erts_ioq_pushqv(&experiment.q,&experiment.input,0)==0);
    assert(experiment.q.size==8 && !experiment.q.b_head[0] && !experiment.q.v_head[0].iov_base && experiment.q.v_head[0].iov_len==2);
    erts_ioq_clear(&experiment.q);assert(erts_refc_read(&experiment.source->intern.refc,1)==1);erts_bin_release(experiment.source);experiment.source=NULL;
    static const char message[]="ERTS IO QUEUE uncorrected normal prepend publishes NULL backing and NULL payload PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.ioq.control",16,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
}
static void uncorrected_partial(void)
{
    begin_mode(1);make_request(1,2);experiment.armed=1;experiment.fail_binary=2;
    assert(erts_ioq_enqv(&experiment.q,&experiment.input,0)==-1 && experiment.failed==1);
    Uint bytes=0;for(SysIOVec *p=experiment.q.v_head;p<experiment.q.v_tail;++p)bytes+=p->iov_len;
    assert(experiment.q.size==8 && bytes==10 && active_allocations()==3);
    erts_ioq_clear(&experiment.q);assert(!active_allocations() && erts_refc_read(&experiment.source->intern.refc,1)==1);
    experiment.fail_binary=0;experiment.armed=0;erts_bin_release(experiment.source);experiment.source=NULL;
    static const char message[]="ERTS IO QUEUE uncorrected append failure leaves published_bytes=10 reported_bytes=8 PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.ioq.control",16,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
}
int main(void)
{
    if(CASE==448)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0);
    if(CASE==449)uncorrected_prepend();
    else if(CASE==450)uncorrected_partial();
    else for(int driver=0;driver<2;++driver) {
        begin_mode(driver);
        if(CASE==433)regular();
        else if(CASE==446)bad_inputs();
        else if(CASE==447 || CASE==448)run_worker();
        else rejected_case();
        finish_mode();unchanged();
    }
    if(CASE==433){begin_mode(0);run_worker();finish_mode();unchanged();}
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0
           && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    if(CASE==433) {
        static const char message[]="ERTS IO QUEUE actual normal driver queues transactional copies unchanged inputs alias snapshots partial drains reference census worker handoff and consuming clear PASS";
        uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.ioq",8,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    } else if(CASE<449) {
        static const char message[]="ERTS IO QUEUE transactional rejection preserves input prefix references and releases unpublished preparation PASS\n";
        knytos_console_write(message,sizeof(message)-1);
    }
    return 0;
}
