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
#include "export.h"
#include "erl_fun.h"
#include "erl_osenv.h"
#include "erl_global_literals.h"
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
#include "erl_term_hashing.h"
#include "erl_map.h"
#include "erl_binary.h"
#include "big.h"
#include "atom.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#include "term-core-vectors.h"
#ifndef CASE
#define CASE 395
#endif
#define HEAP_WORDS 16384
#define WORKER_HEAP_WORDS 4096
static struct {
    int argc,armed;
    unsigned stack_allocations,stack_reallocations,map_allocations;
    void *stack_borrow,*map_borrow;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_bif_snapshot bifs;
    struct erts_knytos_atom_snapshot atoms;
    struct erts_knytos_foundation_snapshot foundation;
    struct erts_knytos_table_snapshot tables;
    struct erts_knytos_progress_snapshot progress;
    struct erts_knytos_code_snapshot code;
    struct erts_knytos_post_snapshot post;
    struct erts_knytos_scheduler_snapshot layout;
    ErtsHeapFactory factory,worker_factory;ErlOffHeap off_heap,worker_off_heap;
    Eterm heap[HEAP_WORDS],worker_heap[WORKER_HEAP_WORDS],terms[TERM_VECTOR_COUNT],aligned;
    Eterm keys[256],values[256],worker_keys[256],worker_values[256],worker_map;
    Eterm *saved_hp,*saved_worker_hp;
    erts_ihash_t hashes[TERM_VECTOR_COUNT],salted[TERM_VECTOR_COUNT];
    byte bytes[4096];
    ErtsPollSet *set;ErtsSysFdType timer;
    ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
} experiment;
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    experiment.saved_hp=experiment.factory.hp;experiment.saved_worker_hp=experiment.worker_factory.hp;
}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__real_erts_sys_realloc(ErtsAlcType_t,void*,void*,Uint);
void *__wrap_erts_sys_realloc(ErtsAlcType_t,void*,void*,Uint);
void *__real_erts_alcu_realloc_ts(ErtsAlcType_t,void*,void*,Uint);
void *__wrap_erts_alcu_realloc_ts(ErtsAlcType_t,void*,void*,Uint);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject_allocation(ErtsAlcType_t type)
{
    if(!experiment.armed)return 0;
    if(type==ERTS_ALC_T_SAVED_ESTACK || type==ERTS_ALC_T_ESTACK)++experiment.stack_allocations;
    if(type==ERTS_ALC_T_TMP)++experiment.map_allocations;
    if((CASE==396 && type==ERTS_ALC_T_SAVED_ESTACK)
       || (CASE==398 && type==ERTS_ALC_T_ESTACK)
       || ((CASE==399 || CASE==400 || CASE==401 || CASE==404) && type==ERTS_ALC_T_TMP)
       || (CASE==402 && type==ERTS_ALC_T_TMP && experiment.map_allocations==2)) {
        capture();errno=ENOMEM;return 1;
    }
    return 0;
}
static void observe_allocation(ErtsAlcType_t type,void *pointer)
{
    /* Borrow only for failure witnesses. The actual hash/map stack owns it. */
    if(experiment.armed && type==ERTS_ALC_T_SAVED_ESTACK && CASE==397)experiment.stack_borrow=pointer;
    if(experiment.armed && type==ERTS_ALC_T_TMP && CASE==402 && experiment.map_allocations==1)experiment.map_borrow=pointer;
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
static int reject_reallocation(ErtsAlcType_t type,void *pointer)
{
    if(experiment.armed && CASE==397 && type==ERTS_ALC_T_SAVED_ESTACK) {
        assert(pointer && pointer==experiment.stack_borrow);++experiment.stack_reallocations;
        capture();errno=ENOMEM;return 1;
    }
    return 0;
}
void *__wrap_erts_sys_realloc(ErtsAlcType_t type,void *extra,void *pointer,Uint size)
{
    if(reject_reallocation(type,pointer))return NULL;
    return __real_erts_sys_realloc(type,extra,pointer,size);
}
void *__wrap_erts_alcu_realloc_ts(ErtsAlcType_t type,void *extra,void *pointer,Uint size)
{
    if(reject_reallocation(type,pointer))return NULL;
    return __real_erts_alcu_realloc_ts(type,extra,pointer,size);
}
static void inspect_references(void)
{
    unsigned count=0;
    for(struct erl_off_heap_header *h=experiment.off_heap.first;h;h=h->next) {
        assert(h->thing_word==HEADER_BIN_REF);BinRef *br=(BinRef*)h;
        assert(!br->val->intern.flags && erts_refc_read(&br->val->intern.refc,1)==1);++count;
    }
    assert(count==3 && !experiment.worker_off_heap.first);
}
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
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==395 || CASE==405)__real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    assert(experiment.factory.hp==experiment.saved_hp && experiment.worker_factory.hp==experiment.saved_worker_hp);
    inspect_references();
    if(CASE==404) {
        struct erts_knytos_bif_snapshot b;
        assert(!knytos_thread_is_startup() && erts_knytos_bif_core_snapshot(&b)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
        assert(experiment.worker_factory.hp>=experiment.worker_heap+512);
    } else {
        unchanged();
        if(CASE==396 || CASE==398)assert(experiment.stack_allocations>0);
        if(CASE==397)assert(experiment.stack_borrow && experiment.stack_reallocations==1);
        if(CASE==401)assert(experiment.worker_factory.hp==experiment.worker_heap+512);
        if(CASE==402)assert(experiment.map_borrow && experiment.map_allocations==2 && experiment.worker_factory.hp>=experiment.worker_heap+512);
        if(CASE==403)assert(experiment.worker_factory.hp==experiment.worker_heap && !experiment.map_allocations);
    }
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==(CASE==404 ? EINVAL : EAGAIN));
    static const char message[]="ERTS TERM CORE terminal rejection retains hash stacks map scratch factory regions binary borrows and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS TERM CORE unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static Eterm *reserve(Uint words)
{return erts_produce_heap(&experiment.factory,words,0);}
static Eterm tuple2(Eterm a,Eterm b)
{Eterm *p=reserve(3);return TUPLE2(p,a,b);}
static Eterm list_cell(Eterm head,Eterm tail)
{Eterm *p=reserve(2);return CONS(p,head,tail);}
static Eterm float_term(double x)
{Eterm *p=reserve(FLOAT_SIZE_OBJECT);FloatDef f;f.fd=x;PUT_DOUBLE(f,p);return make_float(p);}
static Eterm unsigned_big(Uint64 x)
{Eterm *p=reserve(2),*next=p;Eterm t=erts_uint64_to_big(x,&next);assert(next==p+2);return t;}
static Eterm signed_big(Sint64 x)
{Eterm *p=reserve(2),*next=p;Eterm t=erts_sint64_to_big(x,&next);assert(next==p+2);return t;}
static Eterm binary(Uint bytes)
{return erts_hfact_new_binary_from_data(&experiment.factory,0,bytes,experiment.bytes);}
static Eterm sub_bits(Eterm base_term,Uint offset,Uint bits)
{
    Eterm flags;const BinRef *reference;const byte *base;Uint start,size;
    ERTS_GET_BITSTRING_REF(base_term,flags,reference,base,start,size);assert(start==0 && offset+bits<=size);
    Eterm *p=reserve(erts_extracted_bitstring_size(bits)),*next=p;
    Eterm result=erts_build_sub_bitstring(&next,flags,reference,base,offset,bits);
    assert(next<=experiment.factory.hp);return result;
}
static void build_vectors(void)
{
    Eterm *t=experiment.terms;for(unsigned i=0;i<sizeof(experiment.bytes);++i)experiment.bytes[i]=(byte)(37*i+11);
    t[TERM_NIL]=NIL;t[TERM_ZERO]=make_small(0);t[TERM_ONE]=make_small(1);t[TERM_MINUS_ONE]=make_small(-1);
    t[TERM_SMALL_MAX]=make_small(((Sint)1<<59)-1);t[TERM_SMALL_MIN]=make_small(-((Sint)1<<59));
    t[TERM_BIG_POSITIVE]=unsigned_big(UINT64_C(1)<<60);t[TERM_BIG_UNSIGNED]=unsigned_big(UINT64_MAX);t[TERM_BIG_NEGATIVE]=signed_big(INT64_MIN);
    t[TERM_FLOAT_ZERO]=float_term(0.0);t[TERM_FLOAT_NEGATIVE_ZERO]=float_term(-0.0);t[TERM_FLOAT_ONE]=float_term(1.0);t[TERM_FLOAT_NEGATIVE]=float_term(-3.25);t[TERM_FLOAT_LARGE]=float_term(1.0e100);
    t[TERM_ATOM_ASCII]=erts_atom_put((const byte*)"term_alpha",10,ERTS_ATOM_ENC_7BIT_ASCII,0);
    t[TERM_ATOM_UTF8]=erts_atom_put((const byte*)"term_\xce\xba",7,ERTS_ATOM_ENC_UTF8,0);
    t[TERM_EMPTY_TUPLE]=ERTS_GLOBAL_LIT_EMPTY_TUPLE;t[TERM_TUPLE]=tuple2(t[TERM_ATOM_ASCII],make_small(42));
    t[TERM_LIST]=list_cell(make_small(0),list_cell(make_small(1),list_cell(make_small(2),list_cell(make_small(255),NIL))));
    t[TERM_IMPROPER]=list_cell(make_small(1),list_cell(make_small(2),t[TERM_ATOM_ASCII]));
    const byte three[]={1,2,3};Eterm bytes3=erts_hfact_new_binary_from_data(&experiment.factory,0,3,three);
    Eterm pair=list_cell(make_small(1),list_cell(make_small(2),NIL));Eterm *p=reserve(4);t[TERM_NESTED]=TUPLE3(p,pair,tuple2(t[TERM_ATOM_ASCII],t[TERM_FLOAT_NEGATIVE]),bytes3);
    t[TERM_BINARY_EMPTY]=binary(0);const byte one=42;t[TERM_BINARY_ONE]=erts_hfact_new_binary_from_data(&experiment.factory,0,1,&one);
    t[TERM_BINARY_63]=binary(63);t[TERM_BINARY_64]=binary(64);t[TERM_BINARY_65]=binary(65);t[TERM_BINARY_4096]=binary(4096);
    byte *data;t[TERM_BITS_3]=erts_hfact_new_bitstring(&experiment.factory,0,3,&data);data[0]=0xa0;
    t[TERM_BITS_12]=erts_hfact_new_bitstring(&experiment.factory,0,12,&data);data[0]=0xab;data[1]=0xc0;
    t[TERM_OFFSET_521]=sub_bits(t[TERM_BINARY_4096],3,521);t[TERM_OFFSET_520]=sub_bits(t[TERM_BINARY_4096],3,520);
    experiment.aligned=erts_hfact_new_bitstring(&experiment.factory,0,521,&data);memset(data,0,66);erts_copy_bits_fwd(experiment.bytes,3,data,0,521);
    for(unsigned i=0;i<256;++i) {experiment.keys[i]=make_small(i+1);experiment.values[i]=make_small((Sint)(3*(i+1))-7);experiment.worker_keys[255-i]=experiment.keys[i];experiment.worker_values[255-i]=experiment.values[i];}
    static const unsigned sizes[]={0,2,31,32,33,64,256};
    for(unsigned i=0;i<7;++i) {t[TERM_MAP_0+i]=erts_map_from_ks_and_vs(&experiment.factory,experiment.keys,experiment.values,sizes[i]);assert(is_map(t[TERM_MAP_0+i]) && erts_map_size(t[TERM_MAP_0+i])==(Sint)sizes[i]);}
    t[TERM_INTERNAL_DEEP]=NIL;for(unsigned i=0;i<512;++i)t[TERM_INTERNAL_DEEP]=tuple2(t[TERM_FLOAT_ONE],t[TERM_INTERNAL_DEEP]);
    t[TERM_DEEP]=NIL;for(unsigned i=1;i<=512;++i)t[TERM_DEEP]=tuple2(t[TERM_DEEP],make_small(i));
    t[TERM_LONG_LIST]=NIL;for(unsigned i=1024;i>0;--i)t[TERM_LONG_LIST]=list_cell(make_small(i-1),t[TERM_LONG_LIST]);
    /* Semantic duplicate rejection consumes caller heap; never rewind it. */
    Eterm duplicate_keys[33],duplicate_values[33];for(unsigned i=0;i<33;++i){duplicate_keys[i]=make_small(i);duplicate_values[i]=make_small(17);}
    duplicate_keys[1]=duplicate_keys[0];Eterm *before=experiment.factory.hp;
    assert(erts_map_from_ks_and_vs(&experiment.factory,duplicate_keys,duplicate_values,2)==THE_NON_VALUE && experiment.factory.hp>before);
    before=experiment.factory.hp;assert(erts_map_from_ks_and_vs(&experiment.factory,duplicate_keys,duplicate_values,33)==THE_NON_VALUE && experiment.factory.hp>before);
    inspect_references();
}
static void verify_vectors(void)
{
    for(unsigned i=0;i<TERM_VECTOR_COUNT;++i) {
        Uint32 h=make_hash2(experiment.terms[i]);
        if(h!=portable_hashes[i])printf("TERM vector=%u actual=%u expected=%u\n",i,h,portable_hashes[i]);
        assert(h==portable_hashes[i]);assert(erts_internal_hash(experiment.terms[i])==experiment.hashes[i]);
        assert(erts_internal_salted_hash(experiment.terms[i],0)==experiment.hashes[i]);
        assert(erts_internal_salted_hash(experiment.terms[i],UINT64_C(0xdeadbeef))==experiment.salted[i]);
        assert(erts_map_hash(experiment.terms[i])==experiment.hashes[i]);
    }
    assert(make_hash2(experiment.aligned)==portable_hashes[TERM_OFFSET_521]);
    assert(erts_internal_hash(experiment.aligned)==experiment.hashes[TERM_OFFSET_521]);
}
static Uint32 block_hash_result(const byte *bytes,Uint len,Uint budget)
{
    ErtsBlockHashState s;Uint32 h=0;erts_block_hash_init(&s,bytes,len,12345);Uint consumed=0;
    for(unsigned calls=0;;++calls) {assert(calls<8192);Uint n=budget;int done=erts_block_hash(&h,&n,&s);consumed+=n;assert(consumed<=len);if(done){assert(consumed==len && !s.len);return h;}assert(n>0);}
}
static Uint32 iov_hash_result(SysIOVec *iov,Uint count,Uint len,Uint budget)
{
    ErtsIovBlockHashState s;Uint32 h=0;erts_iov_block_hash_init(&s,iov,count,12345);Uint consumed=0;
    for(unsigned calls=0;;++calls) {assert(calls<8192);Uint n=budget;int done=erts_iov_block_hash(&h,&n,&s);consumed+=n;assert(consumed<=len);if(done){assert(consumed==len);return h;}assert(n>0);}
}
static void verify_iov(void)
{
    static const Uint budgets[]={0,1,11,12,13,127,4096};
    static const Uint lengths[]={0,1,5,11,12,13,23,24,25,65,257};
    for(unsigned n=0;n<sizeof(lengths)/sizeof(lengths[0]);++n) {
        Uint len=lengths[n];Uint32 expected=block_hash_result(experiment.bytes,len,4096);
        for(unsigned b=0;b<sizeof(budgets)/sizeof(budgets[0]);++b) {
            assert(block_hash_result(experiment.bytes,len,budgets[b])==expected);
            for(Uint split=0;split<=len;++split) {
                SysIOVec iov[]={{experiment.bytes,0},{experiment.bytes,split},{experiment.bytes+split,0},{experiment.bytes+split,len-split},{experiment.bytes+len,0}};
                assert(iov_hash_result(iov,5,len,budgets[b])==expected);
            }
        }
    }
}
static void *worker(void *payload)
{
    if(CASE==404)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    if(CASE==404)experiment.armed=1;
    experiment.worker_map=erts_map_from_ks_and_vs(&experiment.worker_factory,experiment.worker_keys,experiment.worker_values,256);
    if(CASE==404)__real_abort();
    assert(make_hash2(experiment.worker_map)==portable_hashes[TERM_MAP_256] && erts_internal_hash(experiment.worker_map)==experiment.hashes[TERM_MAP_256]);
    verify_vectors();verify_iov();return payload;
}
static void finish_profile(void)
{
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0
           && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
}
int main(void)
{
    if(CASE!=395 && CASE!=405)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();
    if(CASE==405) {
        byte data[]={1,2,3,4,5};SysIOVec iov[]={{data,2},{data+2,3}};
        assert(block_hash_result(data,5,99)==UINT32_C(2893811518) && iov_hash_result(iov,2,5,99)==UINT32_C(1114824099));
        static const char message[]="ERTS TERM CORE uncorrected IOV flat=2893811518 split=1114824099 counterexample PASS";
        uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.terms.control",18,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
        finish_profile();return 0;
    }
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    ERTS_INIT_OFF_HEAP(&experiment.off_heap);ERTS_INIT_OFF_HEAP(&experiment.worker_off_heap);
    erts_factory_static_init(&experiment.factory,experiment.heap,HEAP_WORDS,&experiment.off_heap);
    erts_factory_static_init(&experiment.worker_factory,experiment.worker_heap,CASE==403 ? 0 : WORKER_HEAP_WORDS,&experiment.worker_off_heap);
    build_vectors();
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0);
    if(CASE>=396 && CASE<=403) {
        experiment.armed=1;capture();
        if(CASE==396 || CASE==397)(void)make_hash2(experiment.terms[TERM_DEEP]);
        else if(CASE==398)(void)erts_internal_hash(experiment.terms[TERM_INTERNAL_DEEP]);
        else if(CASE==399)(void)make_hash2(experiment.terms[TERM_OFFSET_521]);
        else if(CASE==400)(void)erts_internal_hash(experiment.terms[TERM_OFFSET_521]);
        else (void)erts_map_from_ks_and_vs(&experiment.worker_factory,experiment.worker_keys,experiment.worker_values,256);
        __real_abort();
    }
    for(unsigned i=0;i<TERM_VECTOR_COUNT;++i){experiment.hashes[i]=erts_internal_hash(experiment.terms[i]);experiment.salted[i]=erts_internal_salted_hash(experiment.terms[i],UINT64_C(0xdeadbeef));}
    verify_vectors();verify_iov();unchanged();
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);ethr_event_set(&experiment.go);
    void *returned;assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    unchanged();inspect_references();
    /* Exact join ends all borrows. Consume each known normal-binary reference
     * once; no generic factory/node cleanup provider is substituted. */
    for(unsigned i=0;i<TERM_VECTOR_COUNT;++i)experiment.terms[i]=THE_NON_VALUE;experiment.aligned=THE_NON_VALUE;
    while(experiment.off_heap.first) {
        BinRef *owned=(BinRef*)experiment.off_heap.first;experiment.off_heap.first=owned->next;
        Binary *binary=owned->val;owned->val=NULL;erts_bin_release(binary);
    }
    experiment.off_heap.overhead=0;
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    finish_profile();
    static const char message[]="ERTS TERM CORE actual portable internal and sliced IOV hashes static flatmap HAMT constructors retained binary borrows worker reads and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.terms",10,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
