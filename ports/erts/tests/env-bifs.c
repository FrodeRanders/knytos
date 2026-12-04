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
#define CASE 538
#endif
static struct {
    int argc,armed,joined,gate_observed,reject_env;unsigned fragments,temporaries;
    Process process;ErtsHeapFactory factory;ErlOffHeap input_off_heap;
    Eterm input_heap[32768],process_heap[2],*saved_hp;
    Eterm key,empty,utf8,missing,eqkey,zero,negative,surrogate,improper,overkey;
    Eterm hello,cafe,unicode,nested,nestedkey,longvalue,maxvalue,overvalue,longkey,maxkey,rawkey,rawvalue,workerkey;
    uint64_t input_hash;const erts_osenv_t *borrowed_env;unsigned lock_mode;
    struct view {uintptr_t fragments,htop,tree;uint64_t input,fragment_hash,env_hash;Uint words;Sint count,bytes;unsigned lock_mode;} view;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY+1];struct knytos_allocation_stats retained;
    struct erts_knytos_process_snapshot process_index;struct erts_knytos_trace_snapshot trace;
    struct erts_knytos_code_lifecycle_snapshot lifecycle;struct erts_knytos_bif_snapshot bifs;
    struct erts_knytos_atom_snapshot atoms;struct erts_knytos_foundation_snapshot foundation;
    struct erts_knytos_table_snapshot tables;struct erts_knytos_progress_snapshot progress;
    struct erts_knytos_code_snapshot code;struct erts_knytos_post_snapshot post;
    struct erts_knytos_scheduler_snapshot layout;struct erts_knytos_code_storage_snapshot storage;
    ErtsPollSet *set;ErtsSysFdType timer;ethr_event ready,go;ethr_tid tid;ethr_ts_event *peer;
} experiment;
static uint64_t checksum(const void *p,size_t bytes)
{const byte *b=p;uint64_t h=UINT64_C(14695981039346656037);for(size_t i=0;i<bytes;++i)h=(h^b[i])*UINT64_C(1099511628211);return h;}
const erts_osenv_t *__real_erts_sys_rlock_global_osenv(void);
const erts_osenv_t *__wrap_erts_sys_rlock_global_osenv(void);
erts_osenv_t *__real_erts_sys_rwlock_global_osenv(void);
erts_osenv_t *__wrap_erts_sys_rwlock_global_osenv(void);
void __real_erts_sys_runlock_global_osenv(void);void __wrap_erts_sys_runlock_global_osenv(void);
void __real_erts_sys_rwunlock_global_osenv(void);void __wrap_erts_sys_rwunlock_global_osenv(void);
const erts_osenv_t *__wrap_erts_sys_rlock_global_osenv(void)
{const erts_osenv_t *p=__real_erts_sys_rlock_global_osenv();assert(!experiment.borrowed_env);experiment.borrowed_env=p;experiment.lock_mode=1;return p;}
erts_osenv_t *__wrap_erts_sys_rwlock_global_osenv(void)
{erts_osenv_t *p=__real_erts_sys_rwlock_global_osenv();assert(!experiment.borrowed_env);experiment.borrowed_env=p;experiment.lock_mode=2;return p;}
void __wrap_erts_sys_runlock_global_osenv(void)
{assert(experiment.borrowed_env && experiment.lock_mode==1);experiment.borrowed_env=NULL;experiment.lock_mode=0;__real_erts_sys_runlock_global_osenv();}
void __wrap_erts_sys_rwunlock_global_osenv(void)
{assert(experiment.borrowed_env && experiment.lock_mode==2);experiment.borrowed_env=NULL;experiment.lock_mode=0;__real_erts_sys_rwunlock_global_osenv();}
static void visit(void *state,const erts_osenv_data_t *key,const erts_osenv_data_t *value)
{uint64_t *hash=state;*hash^=checksum(key->data,key->length)+UINT64_C(31)*checksum(value->data,value->length);}
static struct view observe(void)
{
    Process *p=&experiment.process;struct view v;memset(&v,0,sizeof(v));
    v.fragments=(uintptr_t)p->mbuf;v.htop=(uintptr_t)p->htop;v.words=p->mbuf_sz;v.lock_mode=experiment.lock_mode;
    v.input=checksum(experiment.input_heap,sizeof(experiment.input_heap));
    for(ErlHeapFragment *f=p->mbuf;f;f=f->next)v.fragment_hash^=checksum(f->mem,f->used_size*sizeof(Eterm));
    const erts_osenv_t *env=experiment.borrowed_env ? experiment.borrowed_env : __real_erts_sys_rlock_global_osenv();
    v.tree=(uintptr_t)env->tree;v.count=env->variable_count;v.bytes=env->content_size;erts_osenv_foreach_native(env,&v.env_hash,visit);
    if(!experiment.borrowed_env)__real_erts_sys_runlock_global_osenv();return v;
}
static void capture(void)
{assert(knytos_allocation_stats(&experiment.retained)==KNYTOS_OK);experiment.view=observe();}
void *__real_erts_sys_alloc(ErtsAlcType_t,void*,Uint);void *__wrap_erts_sys_alloc(ErtsAlcType_t,void*,Uint);
void *__real_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t,void*,Uint);
void *__real_erts_knytos_env_alloc(Uint);void *__wrap_erts_knytos_env_alloc(Uint);
_Noreturn void __real_erts_thr_fatal_error(int,const char*);_Noreturn void __wrap_erts_thr_fatal_error(int,const char*);
_Noreturn void __real_abort(void);_Noreturn void __wrap_abort(void);
static int reject(ErtsAlcType_t type)
{
    if(experiment.armed && (((CASE==539 || CASE==542) && type==ERTS_ALC_T_TMP)
      || ((CASE==540 || CASE==541) && type==ERTS_ALC_T_HEAP_FRAG && ++experiment.fragments==(CASE==541 ? 2u : 1u)))){
        capture();errno=ENOMEM;return 1;
    }return 0;
}
static void *accepted(void *p,ErtsAlcType_t type,Uint bytes)
{if(p && type==ERTS_ALC_T_HEAP_FRAG)memset(p,0xa5,bytes);if(p && type==ERTS_ALC_T_TMP)++experiment.temporaries;return p;}
void *__wrap_erts_sys_alloc(ErtsAlcType_t type,void *extra,Uint bytes)
{return reject(type) ? NULL : accepted(__real_erts_sys_alloc(type,extra,bytes),type,bytes);}
void *__wrap_erts_alcu_alloc_ts(ErtsAlcType_t type,void *extra,Uint bytes)
{return reject(type) ? NULL : accepted(__real_erts_alcu_alloc_ts(type,extra,bytes),type,bytes);}
void *__wrap_erts_knytos_env_alloc(Uint size)
{return experiment.reject_env ? NULL : __real_erts_knytos_env_alloc(size);}
_Noreturn void __wrap_erts_thr_fatal_error(int error,const char *what)
{if(CASE==544 && !strcmp(what,"query native Unix process identifier")){assert(error==ENOTSUP);experiment.gate_observed=1;}__real_erts_thr_fatal_error(error,what);}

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
    static int observing;if(observing++ || CASE==538)__real_abort();
    struct knytos_allocation_stats stats;assert(knytos_allocation_stats(&stats)==KNYTOS_OK);
    assert(stats.blocks==experiment.retained.blocks && stats.requested_bytes==experiment.retained.requested_bytes);
    struct view v=observe();assert(!memcmp(&v,&experiment.view,sizeof(v)) && v.input==experiment.input_hash);
    assert(experiment.factory.hp==experiment.saved_hp && !experiment.input_off_heap.first && !experiment.process.off_heap.first && !experiment.process.wrt_bins);
    assert(experiment.process.common.id==ERTS_INVALID_PID && !erts_ptab_count(&erts_proc) && !BeamOpsAreInitialized());
    if(CASE==539 || CASE==542)assert(v.lock_mode==2);if(CASE==540 || CASE==541)assert(v.lock_mode==1);
    if(CASE==541)assert(v.fragments && experiment.fragments==2);if(CASE==544)assert(experiment.gate_observed);
    if(CASE==542 || CASE==543)assert(!knytos_thread_is_startup() && experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
    else {unchanged();struct erts_knytos_code_lifecycle_snapshot x;assert(erts_knytos_code_lifecycle_snapshot(&x)==0 && !memcmp(&x,&experiment.lifecycle,sizeof(x)));}
    struct knytos_poll_result result;assert(erts_knytos_poll_result(experiment.set,experiment.timer,&result)==((CASE==542 || CASE==543) ? EINVAL : EAGAIN));
    static const char message[]="ERTS ENV BIFS terminal rejection retains real environment lock tree conversion prefixes Process fragments input and worker borrow PASS\n";
    knytos_console_write(message,sizeof(message)-1);__real_abort();
}
static void finalizer(void)
{static const char message[]="ERTS ENV BIFS unexpected finalizer\n";knytos_console_write(message,sizeof(message)-1);}
static Eterm cons(Eterm a,Eterm b){Eterm *p=erts_produce_heap(&experiment.factory,2,0);return CONS(p,a,b);}
static Eterm text(const char *s){Eterm t=NIL;for(size_t n=strlen(s);n;){t=cons(make_small((byte)s[--n]),t);}return t;}
static Eterm repeated(unsigned n,unsigned c){Eterm t=NIL;while(n--)t=cons(make_small(c),t);return t;}
static void equal_list(Eterm got,Eterm expected)
{while(is_list(expected)){assert(is_list(got) && CAR(list_val(got))==CAR(list_val(expected)));got=CDR(list_val(got));expected=CDR(list_val(expected));}assert(got==NIL && expected==NIL);}
static Eterm call(BifFunction fn,Eterm a,Eterm b)
{typedef Eterm(*Function)(BIF_ALIST);Eterm args[2]={a,b};return ((Function)fn)(&experiment.process,args,NULL);}
static void bad(BifFunction fn,Eterm a,Eterm b)
{experiment.process.freason=EXC_NULL;assert(call(fn,a,b)==THE_NON_VALUE && experiment.process.freason==BADARG);experiment.process.freason=EXC_NULL;}
static void build(void)
{
    experiment.key=text("CFG_TEXT");experiment.empty=text("EMPTY");experiment.utf8=text("UTF8");experiment.missing=text("MISSING");
    experiment.eqkey=text("a=b");experiment.zero=cons(make_small(0),NIL);experiment.negative=cons(make_small(-1),NIL);
    experiment.surrogate=cons(make_small(0xd800),NIL);experiment.improper=cons(make_small('k'),am_ok);experiment.overkey=repeated(257,'k');
    experiment.hello=text("hello");experiment.cafe=cons(make_small('c'),cons(make_small('a'),cons(make_small('f'),cons(make_small(233),NIL))));
    experiment.unicode=cons(make_small(233),cons(make_small(0x1f642),NIL));experiment.nested=cons(make_small(233),cons(cons(make_small(0x1f642),NIL),NIL));
    experiment.nestedkey=cons(text("CFG_"),cons(text("TEXT"),NIL));
    experiment.longvalue=repeated(600,'s');experiment.maxvalue=repeated(4096,'m');experiment.overvalue=repeated(4097,'z');
    experiment.longkey=text("LONG");experiment.maxkey=text("MAX");experiment.rawkey=text("RAW");experiment.rawvalue=cons(make_small(255),NIL);experiment.workerkey=text("WORKER");
    experiment.saved_hp=experiment.factory.hp;experiment.input_hash=checksum(experiment.input_heap,sizeof(experiment.input_heap));
}
static int key_is(Eterm key,Eterm expected)
{while(is_list(key) && is_list(expected)){if(CAR(list_val(key))!=CAR(list_val(expected)))return 0;key=CDR(list_val(key));expected=CDR(list_val(expected));}return key==NIL && expected==NIL;}
static void enumerate(void)
{
    unsigned mask=0,count=0;Eterm list=call(os_env_0,NIL,NIL);
    while(is_list(list)){
        Eterm entry=CAR(list_val(list));assert(is_tuple(entry));Eterm *t=tuple_val(entry);assert(arityval(*t)==2);unsigned bit;Eterm expected;
        if(key_is(t[1],experiment.key)){bit=1;expected=experiment.unicode;}
        else if(key_is(t[1],experiment.empty)){bit=2;expected=NIL;}
        else if(key_is(t[1],experiment.utf8)){bit=4;expected=experiment.cafe;}
        else if(key_is(t[1],experiment.maxkey)){bit=8;expected=experiment.maxvalue;}
        else {assert(key_is(t[1],experiment.rawkey));bit=16;expected=experiment.rawvalue;}
        assert(!(mask&bit));mask|=bit;++count;equal_list(t[2],expected);list=CDR(list_val(list));
    }assert(list==NIL && mask==31 && count==5);
}
static void vectors(void)
{
    assert(knytos_environment_count()==3 && !strcmp(getenv("CFG_TEXT"),"hello") && !strcmp(getenv("EMPTY"),""));
    Eterm original=call(os_getenv_1,experiment.key,NIL);equal_list(original,experiment.hello);
    equal_list(call(os_getenv_1,experiment.nestedkey,NIL),experiment.hello);equal_list(call(os_getenv_1,experiment.utf8,NIL),experiment.cafe);
    assert(call(os_getenv_1,experiment.empty,NIL)==NIL && call(os_getenv_1,experiment.missing,NIL)==am_false);
    Eterm invalid[]={NIL,am_ok,experiment.eqkey,experiment.zero,experiment.negative,experiment.surrogate,experiment.improper,experiment.overkey};
    for(unsigned i=0;i<sizeof(invalid)/sizeof(*invalid);++i){bad(os_getenv_1,invalid[i],NIL);bad(os_unsetenv_1,invalid[i],NIL);bad(os_putenv_2,invalid[i],experiment.hello);}
    bad(os_putenv_2,experiment.key,am_ok);bad(os_putenv_2,experiment.key,experiment.zero);bad(os_putenv_2,experiment.key,experiment.overvalue);
    assert(call(os_putenv_2,experiment.key,experiment.nested)==am_true);equal_list(call(os_getenv_1,experiment.key,NIL),experiment.unicode);equal_list(original,experiment.hello);
    assert(!strcmp(getenv("CFG_TEXT"),"hello"));struct knytos_environment_entry entry;assert(knytos_environment_entry(0,&entry)==KNYTOS_OK && entry.key_length==8 && !memcmp(entry.key,"CFG_TEXT",8) && entry.value_length==5 && !memcmp(entry.value,"hello",5));
    struct knytos_allocation_stats before,after;assert(knytos_allocation_stats(&before)==KNYTOS_OK);unsigned temporary=experiment.temporaries;
    struct view view=observe();experiment.reject_env=1;bad(os_putenv_2,experiment.key,experiment.longvalue);experiment.reject_env=0;
    assert(knytos_allocation_stats(&after)==KNYTOS_OK && before.blocks==after.blocks && before.requested_bytes==after.requested_bytes && experiment.temporaries==temporary+1);
    struct view again=observe();assert(!memcmp(&view,&again,sizeof(view)) && !experiment.borrowed_env);equal_list(call(os_getenv_1,experiment.key,NIL),experiment.unicode);
    assert(call(os_putenv_2,experiment.longkey,experiment.longvalue)==am_true);equal_list(call(os_getenv_1,experiment.longkey,NIL),experiment.longvalue);
    assert(call(os_unsetenv_1,experiment.longkey,NIL)==am_true && call(os_unsetenv_1,experiment.longkey,NIL)==am_true && call(os_getenv_1,experiment.longkey,NIL)==am_false);
    assert(call(os_putenv_2,experiment.maxkey,experiment.maxvalue)==am_true);equal_list(call(os_getenv_1,experiment.maxkey,NIL),experiment.maxvalue);
    assert(erts_sys_explicit_8bit_putenv("RAW","\xff")==1);equal_list(call(os_getenv_1,experiment.rawkey,NIL),experiment.rawvalue);enumerate();
    assert(call(os_unsetenv_1,experiment.maxkey,NIL)==am_true && call(os_unsetenv_1,experiment.rawkey,NIL)==am_true);
    uint64_t first,last;assert(knytos_clock_realtime_ns(&first)==KNYTOS_OK);Eterm timestamp=call(os_timestamp_0,NIL,NIL);assert(knytos_clock_realtime_ns(&last)==KNYTOS_OK && is_tuple(timestamp));
    Eterm *t=tuple_val(timestamp);assert(arityval(*t)==3 && is_small(t[1]) && is_small(t[2]) && is_small(t[3]));
    uint64_t mega=unsigned_val(t[1]),sec=unsigned_val(t[2]),micro=unsigned_val(t[3]);assert(sec<1000000 && micro<1000000);uint64_t us=(mega*1000000+sec)*1000000+micro;assert(first/1000<=us && us<=last/1000);
    bad(os_set_signal_2,am_sigterm,am_ignore);bad(os_set_signal_2,am_sigterm,am_default);bad(os_set_signal_2,am_sigterm,am_handle);bad(os_set_signal_2,make_small(7),am_ignore);
    assert(call(os_set_signal_2,am_sigterm,am_ok)==THE_NON_VALUE && experiment.process.freason==(BADARG|EXF_HAS_EXT_INFO) && experiment.process.fvalue==am_badopt);experiment.process.freason=EXC_NULL;
}
static void *worker(void *payload)
{
    if(CASE==542 || CASE==543)experiment.peer=ethr_get_ts_event();ethr_event_set(&experiment.ready);assert(ethr_event_wait(&experiment.go)==0);
    Process *p=&experiment.process;erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);experiment.armed=CASE==542;
    assert(call(os_putenv_2,experiment.workerkey,experiment.longvalue)==am_true);equal_list(call(os_getenv_1,experiment.workerkey,NIL),experiment.longvalue);
    if(CASE==543){capture();erts_thr_fatal_error(ENOTSUP,"retain environment BIF worker");}
    assert(call(os_unsetenv_1,experiment.workerkey,NIL)==am_true);erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);return payload;
}
int main(void)
{
    if(CASE!=538)assert(atexit(finalizer)==0);
    unsigned count;const char *const *profile=erts_knytos_early_profile(&count);
    for(unsigned i=0;i<count;++i)experiment.argv[i]=(char*)profile[i];experiment.argc=count;
    assert(erts_knytos_early_init(&experiment.argc,experiment.argv)==-ENOTSUP);
    erts_knytos_init_vm_foundation();erts_knytos_init_process_core(-1,1024,0);erts_knytos_init_scheduler_layout();erts_knytos_init_post_scheduler();erts_knytos_init_code_foundation();
    init_atom_table();erts_knytos_init_table_core();erts_knytos_init_bif_core();init_load();erts_knytos_init_trace_metadata();erts_knytos_init_code_lifecycle(64);
    experiment.set=erts_knytos_check_io_pollset();assert(erts_knytos_poll_timer(experiment.set,60000,&experiment.timer)==0);
    assert(erts_knytos_bif_core_snapshot(&experiment.bifs)==0 && erts_knytos_atom_core_snapshot(&experiment.atoms)==0 && erts_knytos_foundation_snapshot(&experiment.foundation)==0 && erts_knytos_table_core_snapshot(&experiment.tables)==0);
    assert(erts_knytos_scheduler_snapshot(&experiment.layout)==0 && erts_knytos_post_scheduler_snapshot(&experiment.post)==0 && erts_knytos_code_foundation_snapshot(&experiment.code)==0 && erts_knytos_progress_snapshot(&experiment.progress)==0 && erts_knytos_code_storage_snapshot(&experiment.storage)==0 && erts_knytos_trace_metadata_snapshot(&experiment.trace)==0 && erts_knytos_process_core_snapshot(&experiment.process_index)==0 && erts_knytos_code_lifecycle_snapshot(&experiment.lifecycle)==0);

    Process *p=&experiment.process;erts_init_empty_process(p);p->heap=p->htop=experiment.process_heap;p->stop=p->hend=experiment.process_heap+2;p->heap_sz=2;p->high_water=p->heap;
    erts_factory_static_init(&experiment.factory,experiment.input_heap,32768,&experiment.input_off_heap);build();erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);
    experiment.armed=CASE==539 || CASE==540 || CASE==541;
    if(CASE==539){(void)call(os_putenv_2,experiment.key,experiment.longvalue);__real_abort();}
    if(CASE==540){(void)call(os_getenv_1,experiment.key,NIL);__real_abort();}
    if(CASE==541){(void)call(os_env_0,NIL,NIL);__real_abort();}
    if(CASE==544){capture();(void)call(os_getpid_0,NIL,NIL);__real_abort();}
    vectors();erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    assert(ethr_event_init(&experiment.ready)==0 && ethr_event_init(&experiment.go)==0);
    assert(ethr_thr_create(&experiment.tid,worker,&experiment,NULL)==0 && ethr_event_wait(&experiment.ready)==0);ethr_event_set(&experiment.go);void *returned;
    assert(ethr_thr_join(experiment.tid,&returned)==0 && returned==&experiment);experiment.joined=1;
    assert(ethr_event_destroy(&experiment.ready)==0 && ethr_event_destroy(&experiment.go)==0);
    assert(!experiment.borrowed_env && !experiment.input_off_heap.first && experiment.factory.hp==experiment.saved_hp && checksum(experiment.input_heap,sizeof(experiment.input_heap))==experiment.input_hash);
    for(ErlHeapFragment *f=p->mbuf;f;f=f->next)assert(!f->off_heap.first && !f->off_heap.overhead);assert(!p->off_heap.first && !p->wrt_bins && !erts_atomic_read_nob(&p->psd));
    erts_proc_lock(p,ERTS_PROC_LOCK_MAIN);erts_osenv_t *env=erts_sys_rwlock_global_osenv();erts_osenv_clear(env);erts_sys_rwunlock_global_osenv();assert(call(os_env_0,NIL,NIL)==NIL);erts_proc_unlock(p,ERTS_PROC_LOCK_MAIN);
    p->heap=p->htop=p->stop=p->hend=p->high_water=NULL;p->heap_sz=0;erts_cleanup_empty_process(p);unchanged();assert(erts_knytos_poll_source_close(experiment.set,experiment.timer)==0);
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && erts_knytos_poll_close(erts_knytos_check_io_pollset())==0);
    const char *message="ERTS ENV BIFS actual launch terms Unicode byte fallback bounded conversion replacement rejection enumeration timestamp signal rejection worker and exact join PASS";
    uint32_t truncated=99;assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.env.bifs",13,message,strlen(message),&truncated)==KNYTOS_OK && !truncated);return 0;
}
