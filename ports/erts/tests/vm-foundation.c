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
#include "erl_bif_unique.h"
#include "erl_global_literals.h"
#include "erl_osenv.h"
#include "hash.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
#include "erts_time_core.h"
#include "erts_vm_foundation.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 277
#endif
#define ITERATIONS 128
static struct {
    int argc,armed;
    unsigned rwlocks,hashes;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_foundation_snapshot saved;
    ErtsPollSet *set;
    ErtsSysFdType timer;
    ethr_event ready;
    ethr_tid tids[2];
    ethr_ts_event *peer;
    struct input {ethr_event ready,go,done,finish;unsigned id;Uint32 refs[ITERATIONS][ERTS_REF_NUMBERS];Sint64 monotonic[ITERATIONS];Uint64 unique[ITERATIONS][ERTS_UNIQUE_INT_RAW_VALUES];} inputs[2];
} experiment;
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    if(knytos_thread_is_startup()) assert(erts_knytos_foundation_snapshot(&experiment.saved)==0);
}
void *__real_erts_knytos_literal_chunk_alloc(size_t);
void *__wrap_erts_knytos_literal_chunk_alloc(size_t);
void *__real_erts_alloc_permanent_aligned(ErtsAlcType_t,Uint,Uint);
void *__wrap_erts_alloc_permanent_aligned(ErtsAlcType_t,Uint,Uint);
int __real_ethr_mutex_init(ethr_mutex*);
int __wrap_ethr_mutex_init(ethr_mutex*);
int __real_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
Hash *__real_hash_init(int,Hash*,char*,int,HashFunctions);
Hash *__wrap_hash_init(int,Hash*,char*,int,HashFunctions);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
void *__wrap_erts_knytos_literal_chunk_alloc(size_t size)
{
    if(experiment.armed && CASE==281) {capture();erts_alloc_enomem(ERTS_ALC_T_LITERAL,size);}
    return __real_erts_knytos_literal_chunk_alloc(size);
}
void *__wrap_erts_alloc_permanent_aligned(ErtsAlcType_t type,Uint size,Uint alignment)
{
    if(experiment.armed && CASE==282 && type==ERTS_ALC_T_MREF_TAB) {capture();erts_alloc_enomem(type,size);}
    return __real_erts_alloc_permanent_aligned(type,size,alignment);
}
int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    if(experiment.armed && CASE==280 && erts_knytos_literal_phase()==1) {capture();return ENOMEM;}
    return __real_ethr_mutex_init(mutex);
}
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *mutex,ethr_rwmutex_opt *options)
{
    if(experiment.armed && erts_knytos_unique_phase()==1) {
        ++experiment.rwlocks;
        if(CASE==284 && experiment.rwlocks==2) {capture();return ENOMEM;}
    }
    return __real_ethr_rwmutex_init_opt(mutex,options);
}
Hash *__wrap_hash_init(int type,Hash *table,char *name,int size,HashFunctions functions)
{
    if(experiment.armed && erts_knytos_unique_phase()==1) {
        ++experiment.hashes;
        if(CASE==283 && experiment.hashes==2) {capture();erts_thr_fatal_error(ENOMEM,"inject second reference hash admission rejection");}
    }
    return __real_hash_init(type,table,name,size,functions);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==277) __real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    if(CASE==279) {
        assert(!knytos_thread_is_startup() && erts_knytos_vm_foundation_ready());
        assert(erts_knytos_vm_foundation_phase()==UINT_MAX && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    } else {
        struct erts_knytos_foundation_snapshot value;
        assert(erts_knytos_foundation_snapshot(&value)==0 && !memcmp(&value,&experiment.saved,sizeof(value)));
        unsigned phase=CASE==278 ? 6 : CASE==280 || CASE==281 ? 1 : CASE>=282 && CASE<=284 ? 3 : 0;
        assert(value.phase==phase);
        if(CASE>=282 && CASE<=284) {
            assert(value.literals==4 && value.monitors==2 && value.unique==1 && !value.signals);
            assert(value.reference_owner==(CASE==282 ? 0u : 1u));
            assert(value.hashes==(CASE==283 ? 1u : CASE==284 ? 2u : 0u));
            assert(value.locks==(CASE==282 ? 0u : 1u));
        }
    }
    if(experiment.set) {
        struct knytos_poll_result result;
        assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==(CASE==279 ? EINVAL : EAGAIN));
    }
    static const char message[]="ERTS VM FOUNDATION terminal rejection retains accepted literals reference tables locks prefix and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS VM FOUNDATION unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void *worker(void *payload)
{
    struct input *input=payload;
    assert(erts_knytos_vm_foundation_ready() && erts_knytos_time_core_ready());
    if(CASE==279) {
        experiment.peer=ethr_get_ts_event();capture();ethr_event_set(&experiment.ready);
        erts_knytos_init_vm_foundation();__real_abort();
    }
    ethr_event_set(&input->ready);assert(ethr_event_wait(&input->go)==0);
    for(unsigned n=0;n<ITERATIONS;++n) {
        erts_make_ref_in_array(input->refs[n]);
        assert(erts_is_ordinary_ref_numbers(input->refs[n]) && !erts_get_ref_numbers_thr_id(input->refs[n]));
        input->monotonic[n]=erts_raw_get_unique_monotonic_integer();
        erts_raw_get_unique_integer(input->unique[n]);
        assert(!input->unique[n][0]);
        if(n) assert(input->monotonic[n]>input->monotonic[n-1]);
    }
    ethr_event_set(&input->done);assert(ethr_event_wait(&input->finish)==0);
    return payload;
}
int main(void)
{
    if(CASE!=277) assert(atexit(finalizer)==0);
    if(CASE==286) {capture();erts_knytos_init_vm_foundation();__real_abort();}
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i) experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    if(CASE==285) {erts_knytos_init_time_core();capture();erts_knytos_init_vm_foundation();__real_abort();}
    experiment.armed=1;capture();erts_knytos_init_vm_foundation();experiment.armed=0;
    assert(erts_knytos_foundation_snapshot(&experiment.saved)==0);
    assert(experiment.saved.phase==6 && experiment.saved.literals==4 && experiment.saved.monitors==2 && experiment.saved.unique==4 && experiment.saved.signals==2);
    assert(experiment.saved.literal_chunks==1 && experiment.saved.literal_words_used==2 && experiment.saved.literal_words_reserved==65536);
    assert(experiment.saved.reference_owner && experiment.saved.hashes==2 && experiment.saved.locks==2 && !experiment.saved.hash_objects);
    assert(is_literal_ptr(ERTS_GLOBAL_LIT_EMPTY_TUPLE) && is_tuple(ERTS_GLOBAL_LIT_EMPTY_TUPLE) && arityval(*tuple_val(ERTS_GLOBAL_LIT_EMPTY_TUPLE))==0);
    if(CASE==278) {capture();erts_knytos_init_vm_foundation();__real_abort();}
    assert(ethr_event_init(&experiment.ready)==0);
    unsigned workers=CASE==279 ? 1 : 2;
    if(CASE==277) {
        for(unsigned i=0;i<2;++i) assert(ethr_event_init(&experiment.inputs[i].ready)==0 && ethr_event_init(&experiment.inputs[i].go)==0 && ethr_event_init(&experiment.inputs[i].done)==0 && ethr_event_init(&experiment.inputs[i].finish)==0);
    }
    for(unsigned i=0;i<workers;++i) {experiment.inputs[i].id=i;assert(ethr_thr_create(&experiment.tids[i],worker,&experiment.inputs[i],NULL)==0);}
    if(CASE==279) assert(ethr_event_wait(&experiment.ready)==0);
    if(CASE==277) {
        for(unsigned i=0;i<2;++i) assert(ethr_event_wait(&experiment.inputs[i].ready)==0);
        for(unsigned i=0;i<2;++i) ethr_event_set(&experiment.inputs[i].go);
        for(unsigned i=0;i<2;++i) assert(ethr_event_wait(&experiment.inputs[i].done)==0);
        for(unsigned i=0;i<2;++i) ethr_event_set(&experiment.inputs[i].finish);
    }
    for(unsigned i=0;i<workers;++i) {void *returned;assert(ethr_thr_join(experiment.tids[i],&returned)==0 && returned==&experiment.inputs[i]);}
    assert(CASE==277 && ethr_event_destroy(&experiment.ready)==0);
    for(unsigned i=0;i<2;++i) assert(ethr_event_destroy(&experiment.inputs[i].ready)==0 && ethr_event_destroy(&experiment.inputs[i].go)==0 && ethr_event_destroy(&experiment.inputs[i].done)==0 && ethr_event_destroy(&experiment.inputs[i].finish)==0);
    for(unsigned a=0;a<2*ITERATIONS;++a) for(unsigned b=0;b<a;++b) {
        struct input *left=&experiment.inputs[a/ITERATIONS],*right=&experiment.inputs[b/ITERATIONS];
        unsigned x=a%ITERATIONS,y=b%ITERATIONS;
        assert(memcmp(left->refs[x],right->refs[y],sizeof(left->refs[x])));
        assert(left->monotonic[x]!=right->monotonic[y] && left->unique[x][1]!=right->unique[y][1]);
    }
    struct erl_off_heap_header **offheap;Uint words=65537;
    Eterm *heap=erts_global_literal_allocate(words,&offheap);assert(!*offheap);
    for(Uint i=0;i<words;++i) heap[i]=make_small(0);
    heap[0]=make_arityval(1);heap[1]=make_small(7);
    Eterm tuple=make_tuple(heap);erts_global_literal_register(&tuple);
    assert(is_literal_ptr(tuple) && is_tuple(tuple) && arityval(*tuple_val(tuple))==1 && signed_val(tuple_val(tuple)[1])==7);
    struct erts_knytos_foundation_snapshot after;assert(erts_knytos_foundation_snapshot(&after)==0);
    assert(after.literal_chunks==2 && after.literal_words_used==65539 && after.literal_words_reserved>131072 && !after.hash_objects);
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(experiment.set)==0);
    static const char message[]="ERTS VM FOUNDATION actual literals growth counters concurrent raw identifiers shared time prefix and exact joins PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.foundation",23,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
