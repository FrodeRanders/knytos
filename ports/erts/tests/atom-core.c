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
#include "erl_debugger.h"
#include "code_ix.h"
#include "erl_fun.h"
#include "erl_cpu_topology.h"
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_scheduler_layout.h"
#include "erts_post_scheduler.h"
#include "erts_code_foundation.h"
#include "erts_atom_core.h"
#include "atom.h"
#include "erl_bits.h"
#include "erl_binary.h"
#include "erl_global_literals.h"
#include "erts_progress_native.h"
#include "erts_poll_native.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"
#ifndef CASE
#define CASE 345
#endif
static struct {
    int argc,armed,dynamic_ready;
    unsigned table_allocations;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];
    struct knytos_allocation_stats retained;
    struct erts_knytos_atom_snapshot saved;
    struct erts_knytos_progress_snapshot progress;
    struct erts_knytos_code_snapshot code;
    struct erts_knytos_post_snapshot post;
    struct erts_knytos_scheduler_snapshot layout;
    ErtsPollSet *set;ErtsSysFdType timer;
    ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
    ErtsHeapFactory factory;ErlOffHeap off_heap;Eterm heap[128];
    Eterm inline_binary,refc_binary,filler,dynamic[3];
    byte bytes[256];
    unsigned predefined;
} experiment;
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);
    if(knytos_thread_is_startup()) {
        assert(erts_knytos_atom_core_snapshot(&experiment.saved)==0);
        assert(erts_knytos_progress_snapshot(&experiment.progress)==0);
    }
}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__real_erts_knytos_literal_chunk_alloc(size_t);
void *__wrap_erts_knytos_literal_chunk_alloc(size_t);
int __real_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex*,ethr_rwmutex_opt*);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);
static int reject_allocation(ErtsAlcType_t type)
{
    if(experiment.armed) {
        if(type==ERTS_ALC_T_ATOM_TABLE) ++experiment.table_allocations;
        if((CASE==350 && type==ERTS_ALC_T_ATOM_TABLE && experiment.table_allocations==1)
           || (CASE==351 && type==ERTS_ALC_T_ATOM_TABLE && experiment.table_allocations==2)
           || (CASE==354 && type==ERTS_ALC_T_ATOM_TABLE && experiment.table_allocations==3)
           || (CASE==355 && type==ERTS_ALC_T_ATOM_TABLE && experiment.table_allocations==4)
           || (CASE==352 && type==ERTS_ALC_T_ATOM)) {capture();errno=ENOMEM;return 1;}
    }
    return 0;
}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint size)
{
    if(reject_allocation(type)) return NULL;
    return __real_erts_sys_alloc(type,extra,size);
}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint size)
{
    if(reject_allocation(type)) return NULL;
    return __real_erts_alcu_alloc_ts(type,extra,size);
}
void *__wrap_erts_knytos_literal_chunk_alloc(size_t size)
{
    if(experiment.armed && CASE==353) {capture();erts_alloc_enomem(ERTS_ALC_T_LITERAL,size);}
    return __real_erts_knytos_literal_chunk_alloc(size);
}
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *mutex,ethr_rwmutex_opt *options)
{
    if(experiment.armed && CASE==349 && erts_knytos_atom_core_phase()==1) {capture();return ENOMEM;}
    return __real_ethr_rwmutex_init_opt(mutex,options);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;if(observing++ || CASE==345) __real_abort();
    struct knytos_allocation_stats current;assert(knytos_allocation_stats(&current)==KNYTOS_OK);
    assert(current.blocks==experiment.retained.blocks && current.requested_bytes==experiment.retained.requested_bytes);
    if(CASE==347 || CASE==359) {
        assert(!knytos_thread_is_startup() && erts_knytos_atom_core_ready());
        struct erts_knytos_atom_snapshot value;
        assert(erts_knytos_atom_core_phase()==UINT_MAX && erts_knytos_atom_core_snapshot(&value)==EINVAL);
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    } else {
        struct erts_knytos_atom_snapshot value;
        struct erts_knytos_progress_snapshot progress;
        assert(erts_knytos_atom_core_snapshot(&value)==0 && !memcmp(&value,&experiment.saved,sizeof(value)));
        assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
        unsigned phase=CASE==346 || CASE>=356 ? 4 : CASE==348 ? 0 : CASE==349 ? 1 : CASE<=351 ? 2 : 3;
        assert(value.phase==phase);
        if(CASE==349) assert(!value.lock && !value.hash);
        if(CASE==350) assert(value.lock && !value.hash && !value.directory);
        if(CASE==351) assert(value.hash && !value.directory && !value.hash_objects);
        if(CASE==352) assert(value.directory && !value.records && !value.literals);
        if(CASE==353) assert(value.records==1 && !value.literals && !value.hash_objects && !value.entries);
        if(CASE==354) assert(value.records==1 && value.literals==1 && value.hash_objects==1 && !value.entries && !value.segments);
        if(CASE==355) assert(value.records==1025 && value.literals==1025 && value.hash_objects==1025 && value.entries==1024 && value.segments==1);
        if(CASE==356 || CASE==357) assert(!experiment.off_heap.first && experiment.factory.hp==experiment.heap);
    }
    struct knytos_poll_result result;
    assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==347 || CASE==359) ? EINVAL : EAGAIN));
    static const char message[]="ERTS ATOM CORE terminal rejection retains atom lock hash directory private records literal reservations static factory and original backing PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS ATOM CORE unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static void inspect_atoms(void)
{
    assert(erts_knytos_atom_core_ready() && !erts_get_scheduler_data());
    for(unsigned i=0;i<experiment.predefined;++i) {
        const char *name=erts_knytos_predefined_atom_name(i);Eterm value=THE_NON_VALUE;
        assert(name && erts_atom_get(name,strlen(name),&value,ERTS_ATOM_ENC_7BIT_ASCII) && value==make_atom(i));
        Atom *a=atom_tab(i);assert(a->slot.index==(int)i && is_literal_ptr(a->u.bin));
        assert(a->len==(Sint)strlen(name) && !memcmp(erts_atom_get_name(a),name,a->len));
    }
    if(experiment.dynamic_ready) {
        static const char ascii[]="knytos.atom.fixture",utf8[]={0xce,0xba};
        Eterm value=THE_NON_VALUE;
        assert(erts_atom_get(ascii,sizeof(ascii)-1,&value,ERTS_ATOM_ENC_7BIT_ASCII) && value==experiment.dynamic[0]);
        assert(erts_atom_get(utf8,sizeof(utf8),&value,ERTS_ATOM_ENC_UTF8) && value==experiment.dynamic[1]);
        assert(erts_atom_get((const char*)experiment.bytes,255,&value,ERTS_ATOM_ENC_7BIT_ASCII) && value==experiment.dynamic[2]);
    }
    assert(!erts_knytos_predefined_atom_name(experiment.predefined));
    Eterm missing=THE_NON_VALUE;assert(!erts_atom_get("knytos.absent.atom",18,&missing,ERTS_ATOM_ENC_7BIT_ASCII) && missing==THE_NON_VALUE);
}
static void *worker(void *payload)
{
    if(CASE==347 || CASE==359) {
        experiment.peer=ethr_get_ts_event();capture();ethr_event_set(&experiment.ready);
        if(CASE==347) init_atom_table();
        else (void)erts_atom_put((const byte*)"worker.atom",11,ERTS_ATOM_ENC_7BIT_ASCII,0);
        __real_abort();
    }
    ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    inspect_atoms();return payload;
}
static void inspect_binary(Eterm value,unsigned bytes)
{
    const byte *data;Uint offset,bits;ERTS_GET_BITSTRING(value,data,offset,bits);
    assert(!offset && bits==8*bytes && (!bytes || !memcmp(data,experiment.bytes,bytes)));
}
int main(void)
{
    if(CASE!=345) assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i) experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);
    erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    if(CASE==348) {capture();init_atom_table();__real_abort();}
    erts_knytos_init_code_foundation();
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0);
    if(CASE==353) {
        struct erts_knytos_foundation_snapshot value;assert(erts_knytos_foundation_snapshot(&value)==0);
        Uint words=value.literal_words_reserved-value.literal_words_used;struct erl_off_heap_header **off;
        Eterm *heap=erts_global_literal_allocate(words,&off);assert(!*off);
        heap[0]=make_arityval(words-1);for(Uint i=1;i<words;++i) heap[i]=NIL;
        experiment.filler=make_tuple(heap);erts_global_literal_register(&experiment.filler);
    }
    experiment.armed=1;capture();init_atom_table();experiment.armed=0;
    assert(erts_knytos_atom_core_snapshot(&experiment.saved)==0);
    struct erts_knytos_atom_snapshot *value=&experiment.saved;
    assert(value->phase==4 && value->lock && value->hash && value->directory && value->callbacks);
    assert(value->predefined==1150 && value->entries==1150 && value->records==1150 && value->literals==1150 && value->hash_objects==1150);
    assert(value->segments==2 && value->limit==ATOM_LIMIT && value->text_bytes==11941);
    experiment.predefined=value->predefined;inspect_atoms();
    if(CASE==346) {capture();init_atom_table();__real_abort();}
    if(CASE==358) {capture();erts_thr_progress_register_managed_thread(NULL,NULL,0,0);__real_abort();}
    ERTS_INIT_OFF_HEAP(&experiment.off_heap);
    erts_factory_static_init(&experiment.factory,experiment.heap,CASE==357 ? 0 : 128,&experiment.off_heap);
    if(CASE==356 || CASE==357) {
        if(CASE==356) experiment.factory.mode=FACTORY_TMP;
        capture();(void)erts_hfact_new_binary_from_data(&experiment.factory,0,65,experiment.bytes);__real_abort();
    }
    static const byte ascii[]="knytos.atom.fixture",utf8[]={0xce,0xba};
    experiment.dynamic[0]=erts_atom_put(ascii,sizeof(ascii)-1,ERTS_ATOM_ENC_7BIT_ASCII,0);
    experiment.dynamic[1]=erts_atom_put(utf8,sizeof(utf8),ERTS_ATOM_ENC_UTF8,0);
    memset(experiment.bytes,'a',sizeof(experiment.bytes));
    experiment.dynamic[2]=erts_atom_put(experiment.bytes,255,ERTS_ATOM_ENC_7BIT_ASCII,0);
    for(unsigned i=0;i<3;++i) assert(is_atom(experiment.dynamic[i]) && is_literal_ptr(atom_tab(atom_val(experiment.dynamic[i]))->u.bin));
    assert(atom_tab(atom_val(experiment.dynamic[1]))->latin1_chars==-1 && atom_tab(atom_val(experiment.dynamic[2]))->len==255);
    assert(erts_atom_put(experiment.bytes,255,ERTS_ATOM_ENC_7BIT_ASCII,0)==experiment.dynamic[2]);
    static const byte invalid[]={0xc3,0x28};
    assert(erts_atom_put_index(invalid,2,ERTS_ATOM_ENC_UTF8,0)==ATOM_BAD_ENCODING_ERROR);
    assert(erts_atom_put_index(experiment.bytes,256,ERTS_ATOM_ENC_7BIT_ASCII,0)==ATOM_MAX_CHARS_ERROR);
    assert(erts_knytos_atom_core_snapshot(&experiment.saved)==0 && experiment.saved.entries==1153 && experiment.saved.hash_objects==1153 && experiment.saved.records==1153);
    experiment.dynamic_ready=1;inspect_atoms();
    Eterm empty=erts_hfact_new_binary_from_data(&experiment.factory,0,0,NULL);inspect_binary(empty,0);
    experiment.inline_binary=erts_hfact_new_binary_from_data(&experiment.factory,0,64,experiment.bytes);inspect_binary(experiment.inline_binary,64);assert(!experiment.off_heap.first);
    experiment.refc_binary=erts_hfact_new_binary_from_data(&experiment.factory,0,65,experiment.bytes);inspect_binary(experiment.refc_binary,65);
    assert(experiment.off_heap.first && experiment.off_heap.first->thing_word==HEADER_BIN_REF && !experiment.off_heap.first->next);
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);
    if(CASE!=347 && CASE!=359) ethr_event_set(&experiment.go);
    void *returned;assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    inspect_atoms();inspect_binary(experiment.refc_binary,65);
    struct erts_knytos_atom_snapshot after;assert(erts_knytos_atom_core_snapshot(&after)==0 && !memcmp(&after,&experiment.saved,sizeof(after)));
    struct erts_knytos_progress_snapshot progress;assert(erts_knytos_progress_snapshot(&progress)==0 && !memcmp(&progress,&experiment.progress,sizeof(progress)));
    struct erts_knytos_scheduler_snapshot layout;assert(erts_knytos_scheduler_snapshot(&layout)==0 && !memcmp(&layout,&experiment.layout,sizeof(layout)));
    struct erts_knytos_post_snapshot post;assert(erts_knytos_post_scheduler_snapshot(&post)==0 && !memcmp(&post,&experiment.post,sizeof(post)));
    struct erts_knytos_code_snapshot code;assert(erts_knytos_code_foundation_snapshot(&code)==0 && !memcmp(&code,&experiment.code,sizeof(code)));
    BinRef *reference=(BinRef*)experiment.off_heap.first;Binary *owned=reference->val;
    assert(!owned->intern.flags && erts_refc_read(&owned->intern.refc,1)==1);
    experiment.refc_binary=THE_NON_VALUE;experiment.off_heap.first=NULL;experiment.off_heap.overhead=0;erts_bin_release(owned);
    assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(experiment.set)==0);
    static const char message[]="ERTS ATOM CORE actual predefined atoms tagged literals startup encodings static binary factories worker lookup and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.atoms",18,message,sizeof(message)-1,&truncated)==KNYTOS_OK && !truncated);
    return 0;
}
