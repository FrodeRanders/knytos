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
#include "erts_code_lifecycle.h"
#include "erl_trace.h"
#include "beam_bp.h"
#include "hash.h"
#include "bif.h"
#include "erl_process_dict.h"
#include "erl_nfunc_sched.h"
#include "erl_bif_table.h"
#include "erl_bits.h"
#include "erl_binary.h"
#include "erl_map.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 529
#endif
static struct {
    int argc,armed,joined,gate_observed;
    Process process;
    ErtsHeapFactory factory;ErlOffHeap input_off_heap;
    Eterm input_heap[8192],process_heap[2048],*saved_hp;
    Eterm tuple,list,long_list,map,number,small_binary,binary,shifted,bad_bits,pair;
    byte bytes[1024];uint64_t input_hash,table_hash,trap_hash;unsigned calls;
    struct erts_knytos_process_snapshot process_index;
    struct erts_knytos_trace_snapshot trace;
    struct erts_knytos_code_lifecycle_snapshot lifecycle;
    struct view {uintptr_t fragments,htop;uint64_t input,fragments_hash,table,traps;Uint words;Sint reductions;unsigned reason,calls;} view;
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
    ErtsPollSet *set;ErtsSysFdType timer;
    ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
} experiment;
static uint64_t checksum(const void *p,size_t bytes)
{const byte *b=p;uint64_t h=UINT64_C(14695981039346656037);for(size_t i=0;i<bytes;++i)h=(h^b[i])*UINT64_C(1099511628211);return h;}
static void input_reference(void)
{
    BinRef *r=(BinRef*)experiment.input_off_heap.first;
    assert(r && r->thing_word==HEADER_BIN_REF && !r->next && r->val && !r->val->intern.flags && erts_refc_read(&r->val->intern.refc,1)==1);
}
static uint64_t input_hash(void)
{input_reference();return checksum(experiment.input_heap,sizeof(experiment.input_heap))^checksum(((BinRef*)experiment.input_off_heap.first)->val->orig_bytes,512);}
static struct view observe(void)
{
    Process *p=&experiment.process;struct view v;memset(&v,0,sizeof(v));
    v.fragments=(uintptr_t)p->mbuf;v.htop=(uintptr_t)p->htop;v.words=p->mbuf_sz;v.reductions=p->fcalls;v.reason=p->freason;v.calls=experiment.calls;
    v.input=input_hash();v.table=checksum(erts_u_bifs,74*sizeof(ErtsUBif));v.traps=checksum(bif_trap_exports__,BIF_SIZE*sizeof(Export));
    for(ErlHeapFragment *f=p->mbuf;f;f=f->next)v.fragments_hash^=checksum(f->mem,f->used_size*sizeof(Eterm));return v;
}
static void capture(void)
{assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);experiment.view=observe();}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
_Noreturn void __real_erts_thr_fatal_error(int,const char*);
_Noreturn void __wrap_erts_thr_fatal_error(int,const char*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject(ErtsAlcType_t type)
{if(experiment.armed && type==ERTS_ALC_T_HEAP_FRAG){capture();errno=ENOMEM;return 1;}return 0;}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint bytes)
{if(reject(type))return NULL;void *p=__real_erts_sys_alloc(type,extra,bytes);if(p && type==ERTS_ALC_T_HEAP_FRAG)memset(p,0xa5,bytes);return p;}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint bytes)
{if(reject(type))return NULL;void *p=__real_erts_alcu_alloc_ts(type,extra,bytes);if(p && type==ERTS_ALC_T_HEAP_FRAG)memset(p,0xa5,bytes);return p;}
_Noreturn void __wrap_erts_thr_fatal_error(int error,const char *what)
{
    if((CASE==533 || CASE==534) && !strcmp(what,"dispatch native length trap or trapped error")) {
        assert(error==ENOTSUP && experiment.process.freason==(CASE==533 ? TRAP : BADARG));
        experiment.gate_observed=1;capture();
    }
    if(CASE==537 && !strcmp(what,"initialize native trap before opcodes")){assert(error==ENOTSUP);experiment.gate_observed=1;}
    __real_erts_thr_fatal_error(error,what);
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
    struct erts_knytos_code_storage_snapshot s;assert(erts_knytos_code_storage_snapshot(&s)==0 && !memcmp(&s,&experiment.storage,sizeof(s)));
    struct erts_knytos_trace_snapshot trace;assert(erts_knytos_trace_metadata_snapshot(&trace)==0 && !memcmp(&trace,&experiment.trace,sizeof(trace)));
    struct erts_knytos_process_snapshot index,expected=experiment.process_index;
    expected.exit_callbacks+=experiment.joined;
    assert(erts_knytos_process_core_snapshot(&index)==0 && !memcmp(&index,&expected,sizeof(index)) && !index.table_count);
}







_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==529)__real_abort();
    struct knytos_allocation_stats stats;assert(knytos_allocation_stats(&stats)==KNYTOS_OK);
    assert(stats.blocks==experiment.retained.blocks && stats.requested_bytes==experiment.retained.requested_bytes);
    struct view v=observe();assert(!memcmp(&v,&experiment.view,sizeof(v)) && v.input==experiment.input_hash && v.table==experiment.table_hash && v.traps==experiment.trap_hash);
    assert(experiment.factory.hp==experiment.saved_hp && experiment.process.common.id==ERTS_INVALID_PID && !erts_ptab_count(&erts_proc) && !BeamOpsAreInitialized());
    if(CASE==533 || CASE==534 || CASE==537)assert(experiment.gate_observed);
    if(CASE==535 || CASE==536)assert(!knytos_thread_is_startup() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    else {unchanged();struct erts_knytos_code_lifecycle_snapshot x;assert(erts_knytos_code_lifecycle_snapshot(&x)==0 && !memcmp(&x,&experiment.lifecycle,sizeof(x)));}
    assert(!experiment.process.off_heap.first && !experiment.process.wrt_bins);input_reference();
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==535 || CASE==536) ? EINVAL : EAGAIN));
    static const char message[]="ERTS GUARD DISPATCH terminal rejection retains generated bindings trap storage real Process fragments input binary reduction state and worker borrow PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS GUARD DISPATCH unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static Eterm *reserve(Uint words){return erts_produce_heap(&experiment.factory,words,0);}
static Eterm cons(Eterm a,Eterm b){Eterm *p=reserve(2);return CONS(p,a,b);}
static Eterm tuple2(Eterm a,Eterm b){Eterm *p=reserve(3);return TUPLE2(p,a,b);}
static Eterm bits(Eterm term,Uint offset,Uint size)
{
    Eterm flags;const BinRef *r;const byte *base;Uint start,total;
    ERTS_GET_BITSTRING_REF(term,flags,r,base,start,total);assert(offset+size<=total);
    Eterm *p=reserve(erts_extracted_bitstring_size(size)),*next=p;Eterm result=erts_build_sub_bitstring(&next,flags,r,base,start+offset,size);assert(next<=experiment.factory.hp);return result;
}
static void build(void)
{
    for(unsigned i=0;i<sizeof(experiment.bytes);++i)experiment.bytes[i]=(byte)(i*37+11);
    experiment.binary=erts_hfact_new_binary_from_data(&experiment.factory,0,512,experiment.bytes);
    experiment.small_binary=erts_hfact_new_binary_from_data(&experiment.factory,0,7,experiment.bytes);
    experiment.shifted=bits(experiment.binary,3,128*8);experiment.bad_bits=bits(experiment.binary,0,7);
    experiment.tuple=tuple2(am_ok,make_small(9));experiment.pair=tuple2(make_small(5),make_small(7));
    experiment.list=cons(make_small(1),cons(make_small(2),cons(make_small(3),NIL)));
    experiment.long_list=NIL;for(unsigned i=0;i<64;++i)experiment.long_list=cons(make_small(i),experiment.long_list);
    Eterm keys[2]={am_ok,am_error},values[2]={make_small(9),am_true};experiment.map=erts_map_from_ks_and_vs(&experiment.factory,keys,values,2);assert(is_map(experiment.map));
    Eterm *p=reserve(FLOAT_SIZE_OBJECT);FloatDef f;f.fd=-2.25;PUT_DOUBLE(f,p);experiment.number=make_float(p);
    experiment.saved_hp=experiment.factory.hp;experiment.input_hash=input_hash();
    unsigned seen[BIF_SIZE]={0},count=0;
    for(const ErtsUBif *e=erts_u_bifs;e->bif;++e){assert(e->exp_ix>=0 && e->exp_ix<BIF_SIZE && !seen[e->exp_ix]++);++count;assert(count<=73);}
    assert(count==73 && erts_u_bifs[count].exp_ix==-1 && BIF_SIZE==553);
    experiment.table_hash=checksum(erts_u_bifs,(count+1)*sizeof(ErtsUBif));experiment.trap_hash=checksum(bif_trap_exports__,BIF_SIZE*sizeof(Export));
}
static Eterm invoke(unsigned index,Eterm a,Eterm b,Eterm c)
{
    typedef Eterm(*Function)(BIF_ALIST);Function fn=NULL;
    for(const ErtsUBif *e=erts_u_bifs;e->bif;++e)if(e->exp_ix==(int)index){fn=(Function)e->bif;break;}
    assert(fn);Eterm args[3]={a,b,c};++experiment.calls;return fn(&experiment.process,args,NULL);
}
static void expect(unsigned index,Eterm a,Eterm b,Eterm c,Eterm expected)
{assert(invoke(index,a,b,c)==expected);}
static void bad(unsigned index,Eterm a,Eterm b,Eterm c)
{experiment.process.freason=EXC_NULL;assert(invoke(index,a,b,c)==THE_NON_VALUE && experiment.process.freason==BADARG);experiment.process.freason=EXC_NULL;}
static void slice(Eterm input,Sint position,Sint length,Uint oracle_offset,Uint bytes,unsigned start_bit)
{
    Eterm result=invoke(BIF_binary_part_3,input,make_small(position),make_small(length));
    assert(is_bitstring(result));const byte *base;Uint offset,size;ERTS_GET_BITSTRING(result,base,offset,size);assert(size==bytes*8);
    for(unsigned i=0;i<bytes;++i){unsigned value=0;for(unsigned j=0;j<8;++j){Uint n=offset+8*i+j;value=(value<<1)|((base[n/8]>>(7-n%8))&1);}unsigned expected=0;for(unsigned j=0;j<8;++j){Uint n=start_bit+8*(oracle_offset+i)+j;expected=(expected<<1)|((experiment.bytes[n/8]>>(7-n%8))&1);}assert(value==expected);}
}
static void vectors(void)
{
    Eterm one=make_small(1),two=make_small(2),three=make_small(3),negative=make_small(-7);
    expect(BIF_abs_1,negative,NIL,NIL,make_small(7));expect(BIF_splus_2,one,two,NIL,three);expect(BIF_sminus_2,one,two,NIL,make_small(-1));expect(BIF_stimes_2,make_small(6),make_small(7),NIL,make_small(42));
    expect(BIF_intdiv_2,make_small(17),make_small(5),NIL,three);expect(BIF_rem_2,make_small(17),make_small(5),NIL,two);
    expect(BIF_band_2,make_small(6),three,NIL,two);expect(BIF_bor_2,make_small(4),one,NIL,make_small(5));expect(BIF_bxor_2,three,one,NIL,two);expect(BIF_bsl_2,one,three,NIL,make_small(8));expect(BIF_bsr_2,make_small(8),two,NIL,two);expect(BIF_bnot_1,make_small(0),NIL,NIL,make_small(-1));
    expect(BIF_and_2,am_true,am_false,NIL,am_false);expect(BIF_or_2,am_false,am_true,NIL,am_true);expect(BIF_xor_2,am_true,am_true,NIL,am_false);expect(BIF_not_1,am_true,NIL,NIL,am_false);
    expect(BIF_sgt_2,two,one,NIL,am_true);expect(BIF_sle_2,one,two,NIL,am_true);expect(BIF_seq_2,one,one,NIL,am_true);expect(BIF_sneq_2,one,two,NIL,am_true);
    expect(BIF_element_2,two,experiment.tuple,NIL,make_small(9));expect(BIF_tuple_size_1,experiment.tuple,NIL,NIL,two);expect(BIF_hd_1,experiment.list,NIL,NIL,one);expect(BIF_tl_1,cons(am_ok,NIL),NIL,NIL,NIL);
    experiment.process.fcalls=128;expect(BIF_length_1,experiment.list,NIL,NIL,three);expect(BIF_self_0,NIL,NIL,NIL,ERTS_INVALID_PID);
    expect(BIF_is_atom_1,am_ok,NIL,NIL,am_true);expect(BIF_is_list_1,experiment.list,NIL,NIL,am_true);expect(BIF_is_tuple_1,experiment.tuple,NIL,NIL,am_true);expect(BIF_is_float_1,experiment.number,NIL,NIL,am_true);expect(BIF_is_integer_1,one,NIL,NIL,am_true);expect(BIF_is_number_1,experiment.number,NIL,NIL,am_true);expect(BIF_is_binary_1,experiment.binary,NIL,NIL,am_true);expect(BIF_is_bitstring_1,experiment.bad_bits,NIL,NIL,am_true);expect(BIF_is_boolean_1,am_true,NIL,NIL,am_true);
    expect(BIF_size_1,experiment.tuple,NIL,NIL,two);expect(BIF_byte_size_1,experiment.binary,NIL,NIL,make_small(512));expect(BIF_bit_size_1,experiment.bad_bits,NIL,NIL,make_small(7));expect(BIF_is_map_1,experiment.map,NIL,NIL,am_true);expect(BIF_map_size_1,experiment.map,NIL,NIL,two);expect(BIF_map_get_2,am_ok,experiment.map,NIL,make_small(9));expect(BIF_is_map_key_2,am_error,experiment.map,NIL,am_true);
    expect(BIF_trunc_1,experiment.number,NIL,NIL,make_small(-2));expect(BIF_floor_1,experiment.number,NIL,NIL,make_small(-3));expect(BIF_ceil_1,experiment.number,NIL,NIL,make_small(-2));expect(BIF_round_1,experiment.number,NIL,NIL,make_small(-2));expect(BIF_min_2,one,two,NIL,one);expect(BIF_max_2,one,two,NIL,two);
    Eterm real=invoke(BIF_float_1,make_small(7),NIL,NIL);assert(is_float(real));FloatDef f;GET_DOUBLE(real,f);assert(f.fd==7.0);
    bad(BIF_element_2,make_small(0),experiment.tuple,NIL);bad(BIF_and_2,am_ok,am_true,NIL);bad(BIF_binary_part_3,experiment.binary,make_small(510),make_small(4));bad(BIF_binary_part_3,experiment.bad_bits,make_small(0),make_small(0));
    Eterm small=invoke(BIF_binary_part_2,experiment.binary,experiment.pair,NIL);assert(is_bitstring(small) && bitstring_size(small)==56);
    slice(experiment.binary,5,7,5,7,0);slice(experiment.shifted,2,80,2,80,3);slice(experiment.shifted,90,-70,20,70,3);
}
static void *worker(void *payload)
{
    if(CASE==535 || CASE==536)experiment.peer=ethr_get_ts_event();
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    Process *p=&experiment.process;erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    if(CASE==535){experiment.armed=1;for(unsigned i=0;i<256;++i)slice(experiment.shifted,2,80,2,80,3);__real_abort();}
    /* The factory/input graph remains immutable after publication. */
    expect(BIF_splus_2,make_small(4),make_small(5),NIL,make_small(9));slice(experiment.shifted,2,80,2,80,3);
    if(CASE==536){capture();erts_thr_fatal_error(ENOTSUP,"retain guard dispatch worker");}
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);return payload;
}
int main(void)
{
    if(CASE!=529)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();erts_knytos_init_trace_metadata();erts_knytos_init_code_lifecycle(64);
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0 && erts_knytos_trace_metadata_snapshot(&experiment.trace)==0 && erts_knytos_process_core_snapshot(&experiment.process_index)==0 && erts_knytos_code_lifecycle_snapshot(&experiment.lifecycle)==0);
    Process *p=&experiment.process;erts_init_empty_process(p);p->heap=p->htop=experiment.process_heap;p->stop=p->hend=experiment.process_heap+2048;p->heap_sz=2048;p->high_water=p->heap;
    erts_factory_static_init(&experiment.factory,experiment.input_heap,8192,&experiment.input_off_heap);build();erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    if(CASE==533 || CASE==534){p->fcalls=CASE==533 ? 1 : 128;(void)invoke(BIF_length_1,CASE==533 ? experiment.long_list : am_ok,NIL,NIL);__real_abort();}
    if(CASE==537){capture();erts_init_bif_guard();__real_abort();}
    experiment.armed=CASE==530 || CASE==531 || CASE==532;
    if(CASE==530){slice(experiment.shifted,2,80,2,80,3);__real_abort();}
    if(CASE==531){(void)invoke(BIF_float_1,make_small(7),NIL,NIL);__real_abort();}
    if(CASE==532){(void)invoke(BIF_abs_1,make_small(MIN_SMALL),NIL,NIL);__real_abort();}
    experiment.armed=0;vectors();
    /* The vector builder used one additional cell; close its input preparation
     * before worker publication and keep the resulting graph immutable. */
    experiment.saved_hp=experiment.factory.hp;experiment.input_hash=input_hash();
    erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);experiment.joined=1;
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    assert(input_hash()==experiment.input_hash && experiment.factory.hp==experiment.saved_hp && checksum(erts_u_bifs,74*sizeof(ErtsUBif))==experiment.table_hash && checksum(bif_trap_exports__,BIF_SIZE*sizeof(Export))==experiment.trap_hash);
    for(ErlHeapFragment *f=p->mbuf;f;f=f->next)assert(!f->off_heap.first && !f->off_heap.overhead);assert(!p->off_heap.first && !p->wrt_bins && !erts_atomic_read_nob(&p->psd));
    p->heap=p->htop=p->stop=p->hend=p->high_water=NULL;p->heap_sz=0;erts_cleanup_empty_process(p);
    experiment.binary=experiment.shifted=experiment.bad_bits=NIL;input_reference();BinRef *r=(BinRef*)experiment.input_off_heap.first;experiment.input_off_heap.first=NULL;Binary *binary=r->val;r->val=NULL;erts_bin_release(binary);experiment.input_off_heap.overhead=0;
    unchanged();assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    const char *message="ERTS GUARD DISPATCH actual generated bindings arithmetic predicates maps floats binary slices bit oracle worker borrows and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.guard.dispatch",19,message,strlen(message),&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
