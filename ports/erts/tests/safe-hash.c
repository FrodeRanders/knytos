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
#include "safe_hash.h"
#include "erts_alloc_bootstrap.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 202
#endif
struct entry { SafeHashBucket bucket; unsigned key; uint64_t value; };
struct work { ethr_event gate; unsigned index; struct entry *shared[128]; };
static _Alignas(64) SafeHash table;
/* Byte witnesses only; copied lock wrappers are never adopted or operated on. */
static SafeHash saved;
static struct work workers[2];
static unsigned allocated, freed, constructors, destroyed, reports;
static int arming;
static uint64_t retained_blocks;
static char diagnostic[241];

int __real_ethr_mutex_init(ethr_mutex *);
int __wrap_ethr_mutex_init(ethr_mutex *);
int __real_ethr_mutex_destroy(ethr_mutex *);
int __wrap_ethr_mutex_destroy(ethr_mutex *);
int32_t __real_knytos_console_write(const void *, size_t);
int32_t __wrap_knytos_console_write(const void *, size_t);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);

static uint64_t blocks(void)
{
    struct knytos_allocation_stats s;
    assert(knytos_allocation_stats(&s) == KNYTOS_OK);
    return s.blocks;
}
static void capture(void) { memcpy(&saved, &table, sizeof(saved)); retained_blocks = blocks(); }
int __wrap_ethr_mutex_init(ethr_mutex *mutex)
{
    if (arming && CASE == 206 && constructors == 3) { capture(); return ENOMEM; }
    int status = __real_ethr_mutex_init(mutex);
    if (arming && !status) ++constructors;
    return status;
}
int __wrap_ethr_mutex_destroy(ethr_mutex *mutex)
{
    for (unsigned n = 0; n < SAFE_HASH_LOCK_CNT; ++n)
        if (mutex == &table.lock_vec[n].mtx.mtx) ++destroyed;
    return __real_ethr_mutex_destroy(mutex);
}
int32_t __wrap_knytos_console_write(const void *p, size_t n)
{
    if (n >= 7 && !memcmp(p,"[erts] ",7)) {
        assert(n <= 240); memcpy(diagnostic,p,n); diagnostic[n] = 0; ++reports;
    }
    return __real_knytos_console_write(p,n);
}
static uint64_t value(unsigned key) { return UINT64_C(0x93dbbf00425190a3) ^ key; }
static SafeHashValue hash(void *p) { return ((struct entry *)p)->key * (SafeHashValue)268437017; }
static int compare(void *a, void *b) { return ((struct entry *)a)->key != ((struct entry *)b)->key; }
static void *allocate(void *p)
{
    const struct entry *source = p;
    struct entry *entry = erts_alloc(ERTS_ALC_T_DRV_EV_STATE,sizeof(*entry));
    memset(entry,0,sizeof(*entry)); entry->key = source->key; entry->value = value(source->key);
    __atomic_fetch_add(&allocated,1,__ATOMIC_RELAXED);
    if (CASE == 207 && source->key == 1024) capture();
    return entry;
}
static void release(void *p)
{
    struct entry *entry = p;
    assert(entry->value == value(entry->key));
    __atomic_fetch_add(&freed,1,__ATOMIC_RELAXED);
    erts_free(ERTS_ALC_T_DRV_EV_STATE,entry);
}
static SafeHashFunctions functions = {hash, compare, allocate, release};
static void initialize(int size)
{
    arming = 1;
    assert(safe_hash_init(ERTS_ALC_T_DRV_EV_STATE,&table,"native_io",ERTS_LOCK_FLAGS_CATEGORY_IO,
                          size,functions) == &table);
    arming = 0;
}
static struct entry *put(unsigned key)
{
    struct entry template = {.key=key};
    struct entry *p = safe_hash_put(&table,&template);
    assert(p && p->key == key && p->value == value(key));
    assert(safe_hash_get(&table,&template) == p);
    return p;
}
static void count(void *p, void *argument, void *unused)
{
    (void)unused;
    struct entry *entry = p;
    assert(entry->value == value(entry->key));
    ++*(unsigned *)argument;
}
_Noreturn void __wrap_abort(void)
{
    static int observing;
    if (observing++ || CASE == 202) __real_abort();
    assert(reports == 1 && !destroyed && blocks() == retained_blocks && !freed);
    SafeHash expected = saved;
    if (CASE == 207) {
        erts_atomic_set_nob(&expected.nitems,1025);
        erts_atomic_set_nob(&expected.is_rehashing,1);
        unsigned entries = 0; safe_hash_for_each(&table,count,&entries,NULL);
        assert(entries == 1025 && allocated == 1025 && table.size_mask == 1023);
        assert(strstr(diagnostic,"function=grow native I/O registry error="));
        assert(atoi(strstr(diagnostic,"error=")+6) == EOVERFLOW);
    } else if (CASE == 206) {
        assert(constructors == 3 && table.native_phase == 1 && table.tab);
        assert(strstr(diagnostic,"function=initialize mutex error=12"));
    } else {
        assert(strstr(diagnostic,"function=initialize native I/O registry error=22"));
    }
    assert(!memcmp(&expected,&table,sizeof(table)));
    static const char marker[] = "ERTS SAFE HASH terminal rejection retains complete table locks entries and backing PASS\n";
    assert(__real_knytos_console_write(marker,sizeof(marker)-1) == KNYTOS_OK);
    __real_abort();
}
static void finalizer(void) { static const char m[]="ERTS SAFE HASH unexpected finalizer\n"; __real_knytos_console_write(m,sizeof(m)-1); }
static void log_message(uint32_t level, const char *body)
{
    static const char id[]="erts.io.registry";
    /* Startup calls this only after exact worker drain. A per-domain count
     * cannot isolate this call while peers allocate or retire their state. */
    int quiescent = knytos_thread_is_startup();
    uint32_t truncated = 77; uint64_t before = quiescent ? blocks() : 0;
    assert(knytos_log_event(level,id,sizeof(id)-1,body,strlen(body),&truncated) == KNYTOS_OK);
    assert(!truncated);
    if (quiescent) assert(blocks() == before);
}
static void *worker(void *argument)
{
    if (CASE == 204) { capture(); initialize(16); __real_abort(); }
    struct work *work = argument;
    assert(ethr_event_wait(&work->gate) == 0);
    for (unsigned n = 0; n < 256; ++n) put(work->index*256+n);
    for (unsigned n = 0; n < 128; ++n) work->shared[n] = put(512+n);
    log_message(KNYTOS_LOG_EVENT_DEBUG,"ERTS SAFE HASH worker entries ready");
    return argument;
}
int main(void)
{
    assert(!blocks());
    if (CASE != 202) assert(atexit(finalizer) == 0);
    erts_knytos_bootstrap_allocators();
    if (CASE == 205) { capture(); initialize(15); __real_abort(); }
    initialize(16);
    assert(table.native_phase == 2 && constructors == SAFE_HASH_LOCK_CNT);
    if (CASE == 203) { put(42); capture(); initialize(16); __real_abort(); }
    if (CASE == 207) { for (unsigned n = 0; n < 1025; ++n) put(n); __real_abort(); }
    ethr_late_init_data late = ETHR_LATE_INIT_DATA_DEFAULT_INITER;
    late.main_threads=1; late.reader_groups=1;
    assert(ethr_late_init(&late) == 0);
    erts_errno_late_init();
    uint64_t before_logging=blocks();
    uint32_t flag=77;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"bad]",4,"must-not-emit",13,&flag)==KNYTOS_INVALID && flag==77);
    assert(knytos_log_event(99,"good",4,"must-not-emit",13,&flag)==KNYTOS_INVALID && flag==77);
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"good",4,"bad\nrecord",10,&flag)==KNYTOS_INVALID && flag==77);
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"good",4,NULL,4097,&flag)==KNYTOS_INVALID && flag==77);
    char long_body[601];
    for (unsigned n=0; n<600; n+=3) memcpy(long_body+n,"€",3);
    long_body[600]=0;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO,"erts.io.registry",16,long_body,600,&flag)==KNYTOS_OK && flag==1);
    assert(blocks()==before_logging);
    ethr_tid tids[2];
    for (unsigned n=0; n<2; ++n) {
        workers[n].index=n; assert(ethr_event_init(&workers[n].gate)==0);
        assert(ethr_thr_create(&tids[n],worker,&workers[n],NULL)==0);
        if (CASE == 204) { void *result=NULL; (void)ethr_thr_join(tids[n],&result); __real_abort(); }
    }
    for (unsigned n=0; n<2; ++n) ethr_event_set(&workers[n].gate);
    for (unsigned n=0; n<2; ++n) {
        void *result=NULL; assert(ethr_thr_join(tids[n],&result)==0 && result==&workers[n]);
        ethr_event_destroy(&workers[n].gate);
    }
    SafeHashInfo info;
    safe_hash_get_info(&info,&table);
    assert(info.objs==640 && info.size==1024 && allocated==640 && !freed);
    assert(safe_hash_table_sz(&table)==(int)(sizeof(table)+1024*sizeof(SafeHashBucket*)+sizeof("native_io")));
    for (unsigned n=0; n<128; ++n) assert(workers[0].shared[n]==workers[1].shared[n]);
    unsigned entries=0; safe_hash_for_each(&table,count,&entries,NULL); assert(entries==640);
    for (unsigned n=0; n<640; ++n) {
        struct entry template={.key=n};
        assert(safe_hash_erase(&table,&template)==&template && !safe_hash_get(&table,&template));
    }
    safe_hash_get_info(&info,&table); assert(!info.objs && freed==640);
    assert(knytos_ethr_threads_shutdown()==0 && knytos_ethr_ts_events_clear()==0 && !destroyed);
    log_message(KNYTOS_LOG_EVENT_INFO,"ERTS SAFE HASH real registry concurrent growth exact joins erased entries retained runtime graph PASS");
    return 0;
}
