/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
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
#include "erts_trace_metadata.h"
#include "erl_trace.h"
#include "beam_bp.h"
#include "hash.h"
#include "bif.h"
#include "erl_process_dict.h"
#include "erl_iolist.h"
#include "erl_bits.h"
#include "erl_binary.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 488
#endif
#define DEPTH 512
#define BUFFER 4096
static struct {
    int argc,tracking,joined;
    unsigned stack_active,stack_allocations,stack_reallocations,stack_frees;
    void *stack_borrow; /* Borrowed witness; the actual ErtsEStack owns it. */
    ErtsHeapFactory factory;
    ErlOffHeap off_heap;
    Eterm heap[16384],*saved_hp;
    Eterm mixed,one,empty,deep,deep_bad,deep_empty,late_bad,bad_bits,top_bad;
    Eterm large,second,small,shifted,aligned;
    byte source[2048],expected[BUFFER],output[BUFFER+32],worker_output[BUFFER+32];
    Uint expected_size;
    uint64_t original_input_hash;
    struct knytos_allocation_stats retained;
    struct observation {uint64_t input,output,worker;uintptr_t hp,stack;unsigned active;} observation;
    struct erts_knytos_trace_snapshot trace;
    struct erts_knytos_process_snapshot process_index;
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
    ErtsPollSet *set;ErtsSysFdType timer;
    ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
} experiment;
static uint64_t checksum(const void *p,size_t size)
{
    const unsigned char *b=p;uint64_t h=UINT64_C(14695981039346656037);
    for(size_t i=0;i<size;++i)h=(h^b[i])*UINT64_C(1099511628211);
    return h;
}
static unsigned inspect_references(void)
{
    unsigned count=0;
    for(struct erl_off_heap_header *h=experiment.off_heap.first;h;h=h->next) {
        BinRef *r=(BinRef*)h;assert(r->thing_word==HEADER_BIN_REF && r->val && !r->val->intern.flags);
        assert(erts_refc_read(&r->val->intern.refc,1)==1);++count;
    }
    assert(count==2);return count;
}
static uint64_t input_hash(void)
{
    uint64_t h=checksum(experiment.heap,sizeof(experiment.heap));
    unsigned i=0;
    for(struct erl_off_heap_header *p=experiment.off_heap.first;p;p=p->next) {
        Binary *b=((BinRef*)p)->val;
        h^=checksum(b->orig_bytes,(size_t)b->orig_size)+(++i)*UINT64_C(0x9e3779b97f4a7c15);
    }
    return h;
}
static struct observation observe(void)
{
    struct observation v;memset(&v,0,sizeof(v));v.input=input_hash();
    v.output=checksum(experiment.output,sizeof(experiment.output));
    v.worker=checksum(experiment.worker_output,sizeof(experiment.worker_output));
    v.hp=(uintptr_t)experiment.factory.hp;v.stack=(uintptr_t)experiment.stack_borrow;v.active=experiment.stack_active;
    return v;
}
static void capture(void)
{assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);experiment.observation=observe();}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__real_erts_sys_realloc(ErtsAlcType_t,void*,void*,Uint);
void *__wrap_erts_sys_realloc(ErtsAlcType_t,void*,void*,Uint);
void *__real_erts_alcu_realloc_ts(ErtsAlcType_t,void*,void*,Uint);
void *__wrap_erts_alcu_realloc_ts(ErtsAlcType_t,void*,void*,Uint);
void __real_erts_sys_free(ErtsAlcType_t,void*,void*);
void __wrap_erts_sys_free(ErtsAlcType_t,void*,void*);
void __real_erts_alcu_free_ts(ErtsAlcType_t,void*,void*);
void __wrap_erts_alcu_free_ts(ErtsAlcType_t,void*,void*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject_allocation(ErtsAlcType_t type)
{
    if(experiment.tracking && type==ERTS_ALC_T_ESTACK) {
        ++experiment.stack_allocations;
        if(CASE==489 || CASE==491) {capture();errno=ENOMEM;return 1;}
    }
    return 0;
}
static void accept_allocation(ErtsAlcType_t type,void *pointer)
{
    if(experiment.tracking && type==ERTS_ALC_T_ESTACK && pointer) {
        assert(!experiment.stack_active);experiment.stack_borrow=pointer;experiment.stack_active=1;
    }
}
static int reject_reallocation(ErtsAlcType_t type,void *pointer)
{
    if(experiment.tracking && type==ERTS_ALC_T_ESTACK) {
        assert(experiment.stack_active && experiment.stack_borrow==pointer);++experiment.stack_reallocations;
        if(CASE==490 || CASE==492 || CASE==493) {capture();errno=ENOMEM;return 1;}
    }
    return 0;
}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint size)
{if(reject_allocation(type))return NULL;void *p=__real_erts_sys_alloc(type,extra,size);accept_allocation(type,p);return p;}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint size)
{if(reject_allocation(type))return NULL;void *p=__real_erts_alcu_alloc_ts(type,extra,size);accept_allocation(type,p);return p;}
void *__wrap_erts_sys_realloc(ErtsAlcType_t type,void *extra,void *pointer,Uint size)
{if(reject_reallocation(type,pointer))return NULL;void *p=__real_erts_sys_realloc(type,extra,pointer,size);if(experiment.tracking && type==ERTS_ALC_T_ESTACK)experiment.stack_borrow=p;return p;}
void *__wrap_erts_alcu_realloc_ts(ErtsAlcType_t type,void *extra,void *pointer,Uint size)
{if(reject_reallocation(type,pointer))return NULL;void *p=__real_erts_alcu_realloc_ts(type,extra,pointer,size);if(experiment.tracking && type==ERTS_ALC_T_ESTACK)experiment.stack_borrow=p;return p;}
static void observe_free(ErtsAlcType_t type,void *pointer)
{
    if(experiment.tracking && type==ERTS_ALC_T_ESTACK) {
        assert(experiment.stack_active && experiment.stack_borrow==pointer);
        experiment.stack_active=0;experiment.stack_borrow=NULL;++experiment.stack_frees;
    }
}
void __wrap_erts_sys_free(ErtsAlcType_t type,void *extra,void *pointer)
{observe_free(type,pointer);__real_erts_sys_free(type,extra,pointer);}
void __wrap_erts_alcu_free_ts(ErtsAlcType_t type,void *extra,void *pointer)
{observe_free(type,pointer);__real_erts_alcu_free_ts(type,extra,pointer);}
static void unchanged(void)
{
    struct erts_knytos_bif_snapshot b;assert(erts_knytos_bif_core_snapshot(&b)==0 && !memcmp(&b,&experiment.bifs,sizeof(b)));
    struct erts_knytos_atom_snapshot a;assert(erts_knytos_atom_core_snapshot(&a)==0 && !memcmp(&a,&experiment.atoms,sizeof(a)));
    struct erts_knytos_foundation_snapshot f;assert(erts_knytos_foundation_snapshot(&f)==0 && !memcmp(&f,&experiment.foundation,sizeof(f)));
    struct erts_knytos_table_snapshot t;assert(erts_knytos_table_core_snapshot(&t)==0 && !memcmp(&t,&experiment.tables,sizeof(t)));
    struct erts_knytos_progress_snapshot p;assert(erts_knytos_progress_snapshot(&p)==0 && !memcmp(&p,&experiment.progress,sizeof(p)));
    struct erts_knytos_scheduler_snapshot l;assert(erts_knytos_scheduler_snapshot(&l)==0 && !memcmp(&l,&experiment.layout,sizeof(l)));
    struct erts_knytos_post_snapshot post;assert(erts_knytos_post_scheduler_snapshot(&post)==0 && !memcmp(&post,&experiment.post,sizeof(post)));
    struct erts_knytos_code_snapshot c;assert(erts_knytos_code_foundation_snapshot(&c)==0 && !memcmp(&c,&experiment.code,sizeof(c)));
    struct erts_knytos_code_storage_snapshot s;assert(erts_knytos_code_storage_snapshot(&s)==0 && !memcmp(&s,&experiment.storage,sizeof(s)));
    struct erts_knytos_trace_snapshot trace;assert(erts_knytos_trace_metadata_snapshot(&trace)==0 && !memcmp(&trace,&experiment.trace,sizeof(trace)));
    struct erts_knytos_process_snapshot index,expected=experiment.process_index;
    expected.exit_callbacks+=experiment.joined;
    assert(erts_knytos_process_core_snapshot(&index)==0 && !memcmp(&index,&expected,sizeof(index)) && !index.table_count);
}




_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==488 || CASE==495)__real_abort();
    struct knytos_allocation_stats stats;assert(knytos_allocation_stats(&stats)==KNYTOS_OK);
    assert(stats.blocks==experiment.retained.blocks && stats.requested_bytes==experiment.retained.requested_bytes);
    struct observation v=observe();assert(!memcmp(&v,&experiment.observation,sizeof(v)));
    assert(v.input==experiment.original_input_hash && experiment.factory.hp==experiment.saved_hp);inspect_references();
    assert(experiment.stack_active==((CASE==490 || CASE==492 || CASE==493) ? 1u : 0u));
    if(CASE==493 || CASE==494)assert(!knytos_thread_is_startup() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    else unchanged();
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==493 || CASE==494) ? EINVAL : EAGAIN));
    static const char message[]="ERTS IOLIST terminal rejection retains traversal stack input binaries output prefix worker borrow and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS IOLIST unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static Eterm *reserve(Uint words)
{return erts_produce_heap(&experiment.factory,words,0);}
static Eterm cell(Eterm head,Eterm tail)
{Eterm *p=reserve(2);return CONS(p,head,tail);}
static Eterm binary(Uint bytes)
{return erts_hfact_new_binary_from_data(&experiment.factory,0,bytes,experiment.source);}
static Eterm sub_bits(Eterm term,Uint offset,Uint bits)
{
    Eterm flags;const BinRef *reference;const byte *base;Uint start,size;
    ERTS_GET_BITSTRING_REF(term,flags,reference,base,start,size);assert(start==0 && offset+bits<=size);
    Eterm *p=reserve(erts_extracted_bitstring_size(bits)),*next=p;
    Eterm out=erts_build_sub_bitstring(&next,flags,reference,base,offset,bits);
    assert(next<=experiment.factory.hp);return out;
}
static void build(void)
{
    for(unsigned i=0;i<sizeof(experiment.source);++i)experiment.source[i]=(byte)(37*i+11);
    experiment.large=binary(512);experiment.second=binary(1024);experiment.small=binary(7);experiment.empty=binary(0);
    experiment.shifted=sub_bits(experiment.second,3,128*8);experiment.aligned=sub_bits(experiment.large,7*8,11*8);
    experiment.bad_bits=sub_bits(experiment.large,3,7);
    Eterm inner=cell(make_small(255),cell(experiment.small,cell(experiment.shifted,NIL)));
    experiment.mixed=cell(make_small(0),cell(inner,cell(experiment.aligned,experiment.large)));
    Uint n=0;experiment.expected[n++]=0;experiment.expected[n++]=255;
    memcpy(experiment.expected+n,experiment.source,7);n+=7;
    for(unsigned i=0;i<128;++i) {
        byte value=0;
        for(unsigned j=0;j<8;++j) {unsigned bit=3+8*i+j;value=(byte)((value<<1)|((experiment.source[bit/8]>>(7-bit%8))&1));}
        experiment.expected[n++]=value;
    }
    memcpy(experiment.expected+n,experiment.source+7,11);n+=11;
    memcpy(experiment.expected+n,experiment.source,512);n+=512;experiment.expected_size=n;
    experiment.one=cell(make_small(17),NIL);experiment.deep=experiment.one;
    experiment.top_bad=make_small(3);experiment.deep_bad=cell(am_error,NIL);experiment.deep_empty=experiment.empty;
    for(unsigned i=0;i<DEPTH;++i) {
        experiment.deep=cell(experiment.deep,cell(make_small(i&255),NIL));
        experiment.deep_bad=cell(experiment.deep_bad,cell(make_small(i&255),NIL));
        experiment.deep_empty=cell(experiment.deep_empty,NIL);
    }
    experiment.late_bad=cell(make_small(11),cell(am_error,NIL));
    inspect_references();experiment.saved_hp=experiment.factory.hp;experiment.original_input_hash=input_hash();
}
static void begin(void)
{assert(!experiment.stack_active);experiment.tracking=1;}
static void end(void)
{
    assert(!experiment.stack_active && !experiment.stack_borrow);experiment.tracking=0;
    assert(experiment.factory.hp==experiment.saved_hp && input_hash()==experiment.original_input_hash);inspect_references();
}
static void guard(const byte *buffer,Uint used)
{
    for(unsigned i=0;i<16;++i)assert(buffer[i]==0xa5);
    for(unsigned i=16+used;i<BUFFER+32;++i)assert(buffer[i]==0xa5);
}
static void mixed(byte *output)
{
    ErlDrvSizeT size=99;begin();assert(erts_iolist_size(experiment.mixed,&size)==0 && size==experiment.expected_size);end();
    memset(output,0xa5,BUFFER+32);begin();assert(erts_iolist_to_buf(experiment.mixed,(char*)output+16,size+7)==7);end();
    assert(!memcmp(output+16,experiment.expected,size));guard(output,(Uint)size);
}
static void deep(byte *output)
{
    ErlDrvSizeT size=0;begin();assert(erts_iolist_size(experiment.deep,&size)==0 && size==DEPTH+1);end();
    memset(output,0xa5,BUFFER+32);begin();assert(erts_iolist_to_buf(experiment.deep,(char*)output+16,size)==0);end();
    assert(output[16]==17);for(unsigned i=0;i<DEPTH;++i)assert(output[17+i]==(byte)i);guard(output,DEPTH+1);
}
static void checks(void)
{
    mixed(experiment.output);deep(experiment.output);
    ErlDrvSizeT size=99;
    begin();assert(erts_iolist_size(experiment.deep_empty,&size)==0 && !size);end();
    begin();assert(erts_iolist_to_buf(experiment.deep_empty,NULL,0)==0);end();
    begin();assert(erts_iolist_to_buf(NIL,NULL,0)==0 && erts_iolist_to_buf(experiment.empty,NULL,0)==0);end();
    begin();assert(erts_iolist_to_buf(experiment.one,NULL,0)==ERTS_IOLIST_TO_BUF_OVERFLOW);end();
    begin();assert(erts_iolist_to_buf(experiment.top_bad,NULL,0)==ERTS_IOLIST_TO_BUF_TYPE_ERROR);end();
    begin();assert(erts_iolist_to_buf(experiment.bad_bits,NULL,0)==ERTS_IOLIST_TO_BUF_TYPE_ERROR);end();
    begin();assert(erts_iolist_size(experiment.deep_bad,&size)!=0 && erts_iolist_size(experiment.bad_bits,&size)!=0);end();
    memset(experiment.output,0xa5,sizeof(experiment.output));
    begin();assert(erts_iolist_to_buf(experiment.deep_bad,(char*)experiment.output+16,BUFFER)==ERTS_IOLIST_TO_BUF_TYPE_ERROR);end();guard(experiment.output,0);
    begin();assert(erts_iolist_to_buf(experiment.late_bad,(char*)experiment.output+16,BUFFER)==ERTS_IOLIST_TO_BUF_TYPE_ERROR);end();
    assert(experiment.output[16]==11);guard(experiment.output,1);
    memset(experiment.output,0xa5,sizeof(experiment.output));
    begin();assert(erts_iolist_to_buf(experiment.deep,(char*)experiment.output+16,2)==ERTS_IOLIST_TO_BUF_OVERFLOW);end();
    assert(experiment.output[16]==17 && !experiment.output[17]);guard(experiment.output,2);
    memset(experiment.output,0xa5,sizeof(experiment.output));
    begin();assert(erts_iolist_to_buf(NIL,(char*)experiment.output+16,(ErlDrvSizeT)(ERTS_UINT_MAX/8)+1)==ERTS_IOLIST_TO_BUF_OVERFLOW);end();guard(experiment.output,0);
    assert(experiment.stack_allocations && experiment.stack_reallocations && experiment.stack_frees);
}
static void release_references(void)
{
    /* Exact join ended all term borrows. Consume only known normal headers. */
    while(experiment.off_heap.first) {
        BinRef *r=(BinRef*)experiment.off_heap.first;experiment.off_heap.first=r->next;
        Binary *binary=r->val;assert(!binary->intern.flags);r->val=NULL;erts_bin_release(binary);
    }
    experiment.off_heap.overhead=0;
}
static void *worker(void *payload)
{
    if(CASE==493 || CASE==494)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    if(CASE==493) {begin();(void)erts_iolist_to_buf(experiment.deep,(char*)experiment.worker_output+16,DEPTH+1);__real_abort();}
    mixed(experiment.worker_output);deep(experiment.worker_output);
    if(CASE==494){capture();erts_thr_fatal_error(ENOTSUP,"retain iolist input worker");}
    return payload;
}
int main(void)
{
    if(CASE!=488 && CASE!=495)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();erts_knytos_init_trace_metadata();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0 && erts_knytos_trace_metadata_snapshot(&experiment.trace)==0 && erts_knytos_process_core_snapshot(&experiment.process_index)==0);
    erts_factory_static_init(&experiment.factory,experiment.heap,16384,&experiment.off_heap);build();
    memset(experiment.output,0xa5,sizeof(experiment.output));memset(experiment.worker_output,0xa5,sizeof(experiment.worker_output));
    if(CASE==495) {
        ErlDrvSizeT size=0;assert(erts_iolist_size(experiment.one,&size)==0 && size==1);
        assert(erts_iolist_to_buf(experiment.one,(char*)experiment.output+16,0)==0);guard(experiment.output,0);
    } else {
        if(CASE==489 || CASE==490) {ErlDrvSizeT size;begin();(void)erts_iolist_size(experiment.deep,&size);__real_abort();}
        if(CASE==491 || CASE==492) {begin();(void)erts_iolist_to_buf(experiment.deep,(char*)experiment.output+16,DEPTH+1);__real_abort();}
        if(CASE==488)checks();
        assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
        assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
        ethr_event_set(&experiment.go);void *returned;
        assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);experiment.joined=1;
        assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    }
    unchanged();assert(experiment.factory.hp==experiment.saved_hp && input_hash()==experiment.original_input_hash);
    inspect_references();release_references();assert(!experiment.off_heap.first && !experiment.stack_active);
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    const char *message=CASE==495 ? "ERTS IOLIST original zero capacity reports success for one byte PASS" :
        "ERTS IOLIST actual sizing conversion zero capacity binary views error prefixes stack disposal worker borrows and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,CASE==495 ? "erts.iolist.control" : "erts.iolist",CASE==495 ? 19 : 11,message,strlen(message),&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
