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
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_poll_native.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#include "erts_sys_env.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 241
#endif
static int armed, reject_allocation, reject_merge;
static unsigned allocations;
static uint64_t retained_bytes, retained_blocks;
static erts_osenv_t local, source;
static erts_osenv_t *initial_owner;
static int constructor_seen;
static ethr_event ready;
static ethr_ts_event *peer;
static char argument[] = "retained callback";
static char *arguments[] = {"beam.knytos", "+A0", NULL};
static int argument_count = 2;

static uint64_t bytes(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    return stats.requested_bytes;
}
static uint64_t blocks(void)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    return stats.blocks;
}
static erts_osenv_data_t text(char *value)
{ return (erts_osenv_data_t){(Sint)strlen(value), value}; }
static void put(erts_osenv_t *env, char *key, char *value)
{
    erts_osenv_data_t k = text(key), v = text(value);
    assert(erts_osenv_put_native(env, &k, &v) == 1);
}
static void get(const erts_osenv_t *env, char *key, char *expected)
{
    char buffer[4096];
    erts_osenv_data_t k = text(key), v = {sizeof(buffer), buffer};
    assert(erts_osenv_get_native(env, &k, &v) == 1);
    assert(v.length == (Sint)strlen(expected) && !memcmp(buffer, expected, v.length));
}
void *__real_erts_knytos_env_alloc(Uint);
void *__wrap_erts_knytos_env_alloc(Uint);
int __real_erts_osenv_put_native(erts_osenv_t *, const erts_osenv_data_t *, const erts_osenv_data_t *);
int __wrap_erts_osenv_put_native(erts_osenv_t *, const erts_osenv_data_t *, const erts_osenv_data_t *);
int __wrap_erts_osenv_put_native(erts_osenv_t *env, const erts_osenv_data_t *key, const erts_osenv_data_t *value)
{
    if (CASE == 248 && armed) initial_owner = env;
    return __real_erts_osenv_put_native(env,key,value);
}
int __real_ethr_rwmutex_init_opt(ethr_rwmutex *, ethr_rwmutex_opt *);
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *, ethr_rwmutex_opt *);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);

void *__wrap_erts_knytos_env_alloc(Uint size)
{
    ++allocations;
    if (reject_allocation) return NULL;
    if (((reject_merge && CASE == 247) || (armed && CASE == 248)) && allocations == 2) {
        retained_bytes = bytes(); retained_blocks = blocks();
        return NULL;
    }
    return __real_erts_knytos_env_alloc(size);
}
int __wrap_ethr_rwmutex_init_opt(ethr_rwmutex *lock, ethr_rwmutex_opt *options)
{
    if (armed && CASE == 244) return ENOMEM;
    return __real_ethr_rwmutex_init_opt(lock, options);
}
_Noreturn void __wrap_abort(void)
{
    static int observing;
    if (observing++ || CASE == 241) __real_abort();
    assert(bytes() == retained_bytes && blocks() == retained_blocks);
    if (CASE == 243) {
        assert(!knytos_thread_is_startup() && peer && (peer->iflgs & ETHR_TS_EV_BUSY));
        assert(!strcmp(argument, "retained callback") && erts_knytos_sys_env_ready());
    } else {
        assert(knytos_thread_is_startup());
        unsigned phase = erts_knytos_sys_env_phase();
        assert(phase == (CASE == 244 || CASE == 248 ? 1u : CASE == 245 || CASE == 246 ? 0u : 2u));
    }
    if (CASE == 248) {
        assert(initial_owner && initial_owner->variable_count == 1 && !erts_knytos_sys_env_ready() && !erts_knytos_sys_args_ready());
        get(initial_owner,"LAUNCH_GREETING","native-\xce\xbb");
    }
    if (CASE == 247) {
        assert(local.variable_count == 2 && source.variable_count == 2);
        get(&local, "original", "retained");
        erts_osenv_data_t a = text("A"), b = text("B");
        int has_a = erts_osenv_get_native(&local,&a,NULL), has_b = erts_osenv_get_native(&local,&b,NULL);
        assert(has_a + has_b == 1);
        if (has_a) get(&local,"A","one"); else get(&local,"B","two");
        get(&source,"A","one"); get(&source,"B","two");
    }
    static const char message[] = "ERTS SYS ENV terminal rejection retains complete environment and startup owners PASS\n";
    knytos_console_write(message, sizeof(message)-1);
    __real_abort();
}
__attribute__((constructor)) static void environment_constructor(void)
{
    if (CASE == 241 || CASE == 248) {
        assert(knytos_environment_count() == 2);
        assert(!strcmp(getenv("LAUNCH_GREETING"),"native-\xce\xbb") && !strcmp(getenv("EMPTY"),""));
    }
    constructor_seen = 1;
}
__attribute__((destructor)) static void environment_finalizer(void)
{
    if (CASE == 241) {
        assert(constructor_seen && getenv("LAUNCH_GREETING")[0] == 'N' && !strcmp(getenv("EMPTY"),""));
        static const char message[] = "ERTS SYS ENV envp before constructors and retained through finalizers PASS\n";
        knytos_console_write(message,sizeof(message)-1);
    }
}
static void finalizer(void)
{
    static const char message[] = "ERTS SYS ENV unexpected finalizer\n";
    knytos_console_write(message, sizeof(message)-1);
}
static void *worker(void *arg)
{
    if (CASE == 243) {
        assert(arg == argument);
        peer = ethr_get_ts_event();
        retained_bytes = bytes(); retained_blocks = blocks();
        ethr_event_set(&ready);
        erts_sys_env_init(); __real_abort();
    }
    char *key = arg;
    for (unsigned n = 0; n < 32; ++n) {
        assert(erts_sys_explicit_8bit_putenv(key, "native-\xce\xbb") == 1);
        char value[16]; size_t size = sizeof(value);
        assert(erts_sys_explicit_8bit_getenv(key, value, &size) == 1);
        assert(size == 9 && !strcmp(value, "native-\xce\xbb"));
    }
    return arg;
}
static unsigned visited, seen;
static void visit(void *arg, const erts_osenv_data_t *key, const erts_osenv_data_t *value)
{
    static const char *keys[] = {"A","AA","B","MiXeD","empty","mixed"};
    static const char *values[] = {"first","replaced","added","upper","","lower"};
    assert(arg == &local && key->length > 0 && key->length <= 256 && value->length >= 0);
    unsigned index = 0;
    while (index < 6 && ((Sint)strlen(keys[index]) != key->length || memcmp(keys[index],key->data,key->length))) ++index;
    assert(index < 6 && !(seen & (1u << index)));
    assert(value->length == (Sint)strlen(values[index]) && !memcmp(value->data,values[index],value->length));
    seen |= 1u << index; ++visited;
}
static void exercise(void)
{
    uint64_t before = bytes();
    erts_osenv_init(&local); erts_osenv_init(&source);
    put(&local, "A", "first"); put(&local, "AA", "second");
    put(&local, "MiXeD", "upper"); put(&local, "mixed", "lower");
    put(&local, "empty", "");
    get(&local, "MiXeD", "upper"); get(&local, "mixed", "lower"); get(&local, "empty", "");
    char buffer[] = "untouched";
    erts_osenv_data_t k = text("AA"), v = {1, buffer}, saved = v;
    assert(erts_osenv_get_native(&local, &k, NULL) == 1);
    assert(erts_osenv_get_native(&local, &k, &v) == -1 && !memcmp(&v, &saved, sizeof(v)) && !strcmp(buffer,"untouched"));
    k = text("missing"); assert(!erts_osenv_get_native(&local, &k, &v) && !memcmp(&v,&saved,sizeof(v)));
    k.length = -1; assert(erts_osenv_get_native(&local,&k,&v) == -1 && erts_osenv_unset_native(&local,&k) == -1);
    k = text("AA"); v = text("replacement");
    uint64_t retained = bytes(); int old_count = local.variable_count, old_size = local.content_size;
    reject_allocation = 1;
    assert(erts_osenv_put_native(&local,&k,&v) == -1);
    reject_allocation = 0;
    assert(bytes() == retained && local.variable_count == old_count && local.content_size == old_size);
    get(&local,"AA","second");
    put(&source,"AA","replaced"); put(&source,"B","added");
    erts_osenv_merge(&local,&source,0); get(&local,"AA","second");
    erts_osenv_merge(&local,&source,1); get(&local,"AA","replaced");
    retained = bytes(); unsigned attempts = allocations;
    erts_osenv_merge(&local,&local,1);
    assert(bytes() == retained && allocations == attempts && local.variable_count == 6);
    erts_osenv_foreach_native(&local,&local,visit); assert(visited == 6 && seen == 63);
    erts_osenv_clear(&local); erts_osenv_clear(&source); assert(bytes() == before);
    char key[257], value[4097]; memset(value,'v',4096); value[4096] = 0;
    for (unsigned n = 0; n < 128; ++n) {snprintf(key,sizeof(key),"key%03u",n);put(&local,key,"v");}
    k = text("overflow"); v = text("v"); retained = bytes();
    assert(erts_osenv_put_native(&local,&k,&v) == -1 && bytes() == retained && local.variable_count == 128);
    put(&local,"key000","replacement");
    k = text("key064"); assert(erts_osenv_unset_native(&local,&k) == 1 && !erts_osenv_unset_native(&local,&k));
    put(&local,"new","reused"); erts_osenv_clear(&local); assert(bytes() == before);
    for (unsigned n = 0; n < 15; ++n) {snprintf(key,sizeof(key),"key%03u",n);put(&local,key,value);}
    k = text("sixteenth"); v = text(value); retained = bytes();
    assert(erts_osenv_put_native(&local,&k,&v) == -1 && bytes() == retained && local.variable_count == 15);
    put(&local,"key000",""); put(&local,"sixteenth",value);
    memset(key,'k',256); key[256] = 0; put(&source,key,value); get(&source,key,value);
    k = (erts_osenv_data_t){257,key};
    assert(erts_osenv_put_native(&source,&k,&v) == -1);
    k = text("bad=key"); assert(erts_osenv_put_native(&source,&k,&v) == -1);
    k = text("valid"); v.length = -1; assert(erts_osenv_put_native(&source,&k,&v) == -1);
    erts_osenv_clear(&local); erts_osenv_clear(&source); assert(bytes() == before);
}
int main(int argc, char **argv, char **envp)
{
    assert(constructor_seen);
    assert(argc == 1 && argv && argv[0] && !argv[1] && envp);
    if (CASE == 241 || CASE == 248) {
        assert(knytos_environment_count() == 2 && envp[0] && envp[1] && !envp[2]);
        assert(!strcmp(getenv("LAUNCH_GREETING"),"native-\xce\xbb") && !strcmp(getenv("EMPTY"),""));
        /* The writable C copy is distinct from the immutable launch record. */
        if (CASE == 241) getenv("LAUNCH_GREETING")[0] = 'N';
    } else assert(!knytos_environment_count() && !envp[0]);
    if (CASE != 241) assert(atexit(finalizer) == 0);
    erts_knytos_bootstrap_allocators(); erts_knytos_init_check_io(); erts_knytos_init_progress();
    if (CASE != 246) erts_knytos_late_startup();
    retained_bytes = bytes(); retained_blocks = blocks(); armed = 1;
    if (CASE == 246) {erts_sys_env_init(); __real_abort();}
    if (CASE == 245) {int invalid = 0; erl_sys_args(&invalid,arguments); __real_abort();}
    erl_sys_args(&argument_count,arguments);
    assert(argument_count == 2 && !strcmp(arguments[1],"+A0") && !arguments[2]);
    assert(erts_knytos_sys_env_ready() && erts_knytos_sys_args_ready() && erts_knytos_sys_env_phase() == 2);
    retained_bytes = bytes(); retained_blocks = blocks();
    if (CASE == 242) {erl_sys_args(&argument_count,arguments); __real_abort();}
    const erts_osenv_t *env = erts_sys_rlock_global_osenv();
    if (CASE == 241) {
        assert(env->variable_count == 2);
        get(env,"LAUNCH_GREETING","native-\xce\xbb"); get(env,"EMPTY","");
    } else assert(!env->variable_count && !env->content_size && !env->tree);
    erts_sys_runlock_global_osenv();
    if (CASE == 247) {
        erts_osenv_init(&local); erts_osenv_init(&source);
        put(&local,"original","retained"); put(&source,"A","one"); put(&source,"B","two");
        allocations = 0; reject_merge = 1; erts_osenv_merge(&local,&source,1); __real_abort();
    }
    armed = 0;
    exercise();
    assert(erts_sys_explicit_8bit_putenv("main","retained") == 1);
    if (CASE == 243) {
        assert(ethr_event_init(&ready) == 0);
        ethr_tid tid; assert(ethr_thr_create(&tid,worker,argument,NULL) == 0);
        assert(ethr_event_wait(&ready) == 0); ethr_thr_join(tid,NULL); __real_abort();
    }
    ethr_tid tids[2]; char *keys[] = {"worker0","worker1"};
    for (unsigned n = 0; n < 2; ++n) assert(ethr_thr_create(&tids[n],worker,keys[n],NULL) == 0);
    for (unsigned n = 0; n < 2; ++n) {void *result;assert(ethr_thr_join(tids[n],&result) == 0 && result == keys[n]);}
    env = erts_sys_rlock_global_osenv(); assert(env->variable_count == 5); erts_sys_runlock_global_osenv();
    char buffer[] = "untouched"; size_t size = sizeof(buffer), saved_size = size;
    assert(!erts_sys_explicit_host_getenv("main",buffer,&size) && size == saved_size && !strcmp(buffer,"untouched"));
    char original[32]; size_t original_size = sizeof(original);
    assert(erts_sys_explicit_host_getenv("LAUNCH_GREETING",original,&original_size) == 1 && !strcmp(original,"native-\xce\xbb"));
    assert(erts_sys_explicit_8bit_putenv("LAUNCH_GREETING","changed") == 1);
    original_size = sizeof(original);
    assert(erts_sys_explicit_host_getenv("LAUNCH_GREETING",original,&original_size) == 1 && !strcmp(original,"native-\xce\xbb"));

    size = 0; assert(erts_sys_explicit_8bit_getenv("main",buffer,&size) == -1 && !size && !strcmp(buffer,"untouched"));
    size = 2; assert(erts_sys_explicit_8bit_getenv("main",buffer,&size) == -1 && size == 2 && !strcmp(buffer,"untouched"));
    assert(erts_sys_explicit_8bit_putenv("bad=key","value") == -1);
    uint64_t before_clear = bytes();
    erts_osenv_t *mutable = erts_sys_rwlock_global_osenv(); erts_osenv_clear(mutable);
    assert(!mutable->variable_count && !mutable->content_size && !mutable->tree);
    erts_sys_rwunlock_global_osenv();
    assert(bytes() < before_clear);
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    assert(erts_knytos_poll_close(erts_knytos_check_io_pollset()) == 0);
    static const char message[] = "ERTS SYS ENV actual common tree bounded admission copied replacement merge worker locking and exact cleanup PASS";
    uint32_t truncated = 77;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.startup.environment",24,message,sizeof(message)-1,&truncated) == KNYTOS_OK && !truncated);
    return 0;
}
