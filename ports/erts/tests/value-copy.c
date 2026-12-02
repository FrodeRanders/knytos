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
#include "beam_common.h"
#include "beam_load.h"
#include "erts_code_storage.h"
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
#define CASE 424
#endif
#define HEAP_WORDS 16384
#define COPY_WORDS 32768
static struct {
    int argc,armed;
    unsigned stack_allocations,stack_reallocations;
    /* Borrow only for failure witnesses; the actual traversal owns this stack. */
    void *stack_borrow;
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
    struct erts_knytos_code_storage_snapshot storage;
    ErtsHeapFactory factory,copy_factory,worker_factory;
    ErlOffHeap off_heap,copy_off_heap,worker_off_heap;
    Eterm heap[HEAP_WORDS],copy_heap[COPY_WORDS],worker_heap[COPY_WORDS];
    Eterm terms[TERM_VECTOR_COUNT],copies[TERM_VECTOR_COUNT],worker_copies[TERM_VECTOR_COUNT],aligned,compound_map;
    Eterm keys[256],values[256],worker_keys[256],worker_values[256];
    Eterm *saved_hp,*saved_copy_hp,*saved_worker_hp;
    byte bytes[4096];
    ErtsPollSet *set;ErtsSysFdType timer;
    ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
} experiment;
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    experiment.saved_hp=experiment.factory.hp;experiment.saved_copy_hp=experiment.copy_factory.hp;
    experiment.saved_worker_hp=experiment.worker_factory.hp;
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
    if(experiment.armed && type==ERTS_ALC_T_ESTACK) {
        ++experiment.stack_allocations;
        if(CASE==425 || CASE==427 || CASE==428 || CASE==430){capture();errno=ENOMEM;return 1;}
    }
    return 0;
}
static void observe_allocation(ErtsAlcType_t type,void *pointer)
{
    if(experiment.armed && (CASE==426 || CASE==429) && type==ERTS_ALC_T_ESTACK)experiment.stack_borrow=pointer;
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
    if(experiment.armed && (CASE==426 || CASE==429) && type==ERTS_ALC_T_ESTACK) {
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
static unsigned reference_count(ErlOffHeap *list)
{
    unsigned count=0;for(struct erl_off_heap_header *h=list->first;h;h=h->next) {
        assert(h->thing_word==HEADER_BIN_REF && !((BinRef*)h)->val->intern.flags);++count;
    }
    return count;
}
static void inspect_references(void)
{
    assert(reference_count(&experiment.off_heap)==3);
    Binary *binary[3];unsigned census[3]={0};unsigned n=0;
    for(struct erl_off_heap_header *h=experiment.off_heap.first;h;h=h->next)binary[n++]=((BinRef*)h)->val;
    assert(binary[0]!=binary[1] && binary[0]!=binary[2] && binary[1]!=binary[2]);
    ErlOffHeap *lists[]={&experiment.off_heap,&experiment.copy_off_heap,&experiment.worker_off_heap};
    for(unsigned l=0;l<3;++l)for(struct erl_off_heap_header *h=lists[l]->first;h;h=h->next) {
        BinRef *r=(BinRef*)h;assert(r->thing_word==HEADER_BIN_REF && !r->val->intern.flags);
        unsigned i;for(i=0;i<3 && binary[i]!=r->val;++i){}assert(i<3);++census[i];
    }
    for(unsigned i=0;i<3;++i)assert(erts_refc_read(&binary[i]->intern.refc,1)==(erts_aint_t)census[i]);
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
    static int observing;if(observing++ || CASE==424)__real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    assert(experiment.factory.hp==experiment.saved_hp && experiment.copy_factory.hp==experiment.saved_copy_hp
           && experiment.worker_factory.hp==experiment.saved_worker_hp);
    inspect_references();
    if(CASE==427 || CASE==430 || CASE==432) {
        struct erts_knytos_code_storage_snapshot s;
        assert(!knytos_thread_is_startup() && erts_knytos_code_storage_snapshot(&s)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
        if(CASE==432)assert(!reference_count(&experiment.worker_off_heap));
        else assert(reference_count(&experiment.worker_off_heap)==4 && experiment.stack_allocations>0);
    } else {
        unchanged();
        if(CASE==431)assert(!reference_count(&experiment.copy_off_heap));
        else assert(reference_count(&experiment.copy_off_heap)==4);
        if(CASE==425 || CASE==428)assert(experiment.stack_allocations>0);
        if(CASE==426 || CASE==429)assert(experiment.stack_borrow && experiment.stack_reallocations==1);
    }
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==427 || CASE==430 || CASE==432) ? EINVAL : EAGAIN));
    static const char message[]="ERTS VALUE COPY terminal rejection retains traversal stacks copied regions binary references worker borrows and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS VALUE COPY unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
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
static Eterm copy_one(Eterm source,ErtsHeapFactory *factory)
{
    Uint words=size_object(source);Eterm *p=erts_produce_heap(factory,words,0),*next=p;
    Eterm result=copy_struct(source,words,&next,factory->off_heap);
    assert(next==p+words && size_object(result)==words && EQ(source,result));return result;
}
static void copy_all(Eterm *source,Eterm *target,ErtsHeapFactory *factory)
{for(unsigned i=0;i<TERM_VECTOR_COUNT;++i)target[i]=copy_one(source[i],factory);}
static void verify_array(Eterm *terms)
{
    for(unsigned i=0;i<TERM_VECTOR_COUNT;++i) {
        assert(make_hash2(terms[i])==portable_hashes[i] && EQ(terms[i],experiment.terms[i]));
        assert(erts_internal_hash(terms[i])==erts_internal_hash(experiment.terms[i]));
        assert(!is_function2(terms[i],1));
    }
    static const unsigned sizes[]={0,2,31,32,33,64,256};
    for(unsigned m=0;m<7;++m)for(unsigned k=1;k<=257;++k) {
        Eterm key=make_small(k),expected=k<=sizes[m] ? make_small((Sint)(3*k)-7) : THE_NON_VALUE;
        assert(get_map_element(terms[TERM_MAP_0+m],key)==expected);
        assert(get_map_element_hash(terms[TERM_MAP_0+m],key,hashmap_make_hash(key))==expected);
    }
    Eterm key=terms[TERM_DEEP];assert(get_map_element(experiment.compound_map,key)==make_small(73));
    assert(get_map_element_hash(experiment.compound_map,key,hashmap_make_hash(key))==make_small(73));
    assert(get_map_element(experiment.compound_map,terms[TERM_INTERNAL_DEEP])==THE_NON_VALUE);
    for(unsigned i=0;i<9;++i) {
        const Export *e=erts_knytos_bif_trap(i);assert(e && is_function2(e->lambda,e->info.mfa.arity));
        assert(!is_function2(e->lambda,e->info.mfa.arity+1));
    }
}
static void release_references(ErlOffHeap *owner)
{
    /* All worker borrows have ended at exact join. Each known normal header is
     * consumed once; no generic factory/node cleanup provider is substituted. */
    while(owner->first) {
        BinRef *r=(BinRef*)owner->first;owner->first=r->next;Binary *binary=r->val;r->val=NULL;erts_bin_release(binary);
    }
    owner->overhead=0;
}
static void *worker(void *payload)
{
    if(CASE==427 || CASE==430 || CASE==432)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    if(CASE==432){capture();(void)copy_one(experiment.copies[TERM_BINARY_4096],&experiment.worker_factory);__real_abort();}
    copy_all(experiment.copies,experiment.worker_copies,&experiment.worker_factory);
    assert(reference_count(&experiment.worker_off_heap)==4);inspect_references();
    if(CASE==427 || CASE==430) {
        experiment.armed=1;capture();
        if(CASE==427)(void)size_object(experiment.worker_copies[TERM_INTERNAL_DEEP]);
        else (void)get_map_element(experiment.compound_map,experiment.worker_copies[TERM_DEEP]);
        __real_abort();
    }
    verify_array(experiment.terms);verify_array(experiment.copies);verify_array(experiment.worker_copies);return payload;
}
int main(void)
{
    if(CASE!=424)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    ERTS_INIT_OFF_HEAP(&experiment.off_heap);ERTS_INIT_OFF_HEAP(&experiment.copy_off_heap);ERTS_INIT_OFF_HEAP(&experiment.worker_off_heap);
    erts_factory_static_init(&experiment.factory,experiment.heap,HEAP_WORDS,&experiment.off_heap);
    erts_factory_static_init(&experiment.copy_factory,experiment.copy_heap,CASE==431 ? 0 : COPY_WORDS,&experiment.copy_off_heap);
    erts_factory_static_init(&experiment.worker_factory,experiment.worker_heap,CASE==432 ? 0 : COPY_WORDS,&experiment.worker_off_heap);
    build_vectors();Eterm value=make_small(73);
    experiment.compound_map=erts_map_from_ks_and_vs(&experiment.factory,&experiment.terms[TERM_DEEP],&value,1);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0);
    if(CASE==431){capture();(void)copy_one(experiment.terms[TERM_BINARY_4096],&experiment.copy_factory);__real_abort();}
    copy_all(experiment.terms,experiment.copies,&experiment.copy_factory);assert(reference_count(&experiment.copy_off_heap)==4);inspect_references();
    verify_array(experiment.terms);verify_array(experiment.copies);unchanged();
    if(CASE==425 || CASE==426 || CASE==428 || CASE==429) {
        experiment.armed=1;capture();
        if(CASE==425 || CASE==426)(void)size_object(experiment.terms[TERM_INTERNAL_DEEP]);
        else (void)get_map_element(experiment.compound_map,experiment.copies[TERM_DEEP]);
        __real_abort();
    }
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    capture();ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    unchanged();inspect_references();assert(reference_count(&experiment.worker_off_heap)==4);
    for(unsigned i=0;i<TERM_VECTOR_COUNT;++i)experiment.terms[i]=experiment.copies[i]=experiment.worker_copies[i]=THE_NON_VALUE;
    experiment.aligned=experiment.compound_map=THE_NON_VALUE;
    release_references(&experiment.worker_off_heap);inspect_references();
    release_references(&experiment.copy_off_heap);inspect_references();release_references(&experiment.off_heap);
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0
           && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    static const char message[]="ERTS VALUE COPY actual flat sizing copying map lookups fun predicates binary reference census worker copies and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.values",11,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
