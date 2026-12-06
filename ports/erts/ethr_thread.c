/* SPDX-License-Identifier: Apache-2.0 */
#include <errno.h>
#include <stdlib.h>
#include <stdatomic.h>
#include <string.h>

#include "knytos.h"
#include "ethr_thread.h"
#include "ethr_bootstrap.h"
#include "ethr_mutex.h"
#ifdef ERTS_KNYTOS_SMP_PROBE
#include "erts_smp_probe.h"
#endif

enum { THREAD_SLOTS = KNYTOS_THREAD_SLOT_LIMIT, EXIT_HANDLER_LIMIT = 16 };
static struct thread_record {
    int live;
    int detached;
    int running_exit_handlers;
    int exit_handlers_done;
    ethr_tid tid;
    void *(*entry)(void *);
    void *argument;
    void *result;
    void *prepared;
    void (*child_init)(void *);
    atomic_int child_initialized;
    void *stack_limit;
} threads[THREAD_SLOTS];
static void *startup_stack_limit;
static uint64_t next_generation = 1;
static uint64_t identity_key;
static int creation_closed;
/* Startup is the sole writer. Each worker receives its immutable callback
 * and prepared borrow in its retained record before native publication. */
static ethr_init_data create_hooks;
static int hooks_initialized;
static int creation_started;
static int creation_active;
enum { BOOTSTRAP_STANDALONE, BOOTSTRAP_EARLY, BOOTSTRAP_READY };
/* Startup writes before publishing workers; READY is immutable afterwards. */
static int bootstrap_phase;
static int bootstrap_active;
static int thread_status(int status);
/* Startup appends immutable entries, then publishes their count. Each exit
 * captures one count before calling handlers in reverse registration order. */
static void (*exit_handlers[EXIT_HANDLER_LIMIT])(void);
static atomic_size_t exit_handler_count;

struct pending_thread_init {
    /* Runtime-local TSD registration, owned once at this C ABI boundary. */
    uint64_t identity_key;
    ethr_init_data hooks;
};

static void discard_thread_init(struct pending_thread_init *pending)
{
    if (pending->identity_key) {
        if (knytos_tsd_key_delete(pending->identity_key) != KNYTOS_OK) abort();
        pending->identity_key = 0;
    }
}

int ethr_init(ethr_init_data *data)
{
    if (!knytos_thread_is_startup()) return EACCES;
    if (bootstrap_active || creation_active) return EBUSY;
    if (creation_closed) return ECANCELED;
    if (bootstrap_phase || hooks_initialized || creation_started) return EINVAL;
    struct pending_thread_init pending = {
        .hooks = data ? *data : (ethr_init_data) ETHR_INIT_DATA_DEFAULT_INITER,
    };
    bootstrap_active = 1;
    int status = ethr_init_atomics();
    /* Zero is an unused optimization hint, not a fabricated CPU count. */
    if (!status) status = ethr_mutex_lib_init(0);
    if (!status) status = thread_status(knytos_tsd_key_create(&pending.identity_key));
    if (!status) status = knytos_ethr_ts_events_reserve();
    if (!status) {
        identity_key = pending.identity_key;
        pending.identity_key = 0;
        create_hooks = pending.hooks;
        hooks_initialized = 1;
        bootstrap_phase = BOOTSTRAP_EARLY;
    }
    discard_thread_init(&pending);
    bootstrap_active = 0;
    return status;
}

int ethr_late_init(ethr_late_init_data *data)
{
    if (!knytos_thread_is_startup()) return EACCES;
    if (bootstrap_active || creation_active) return EBUSY;
    if (creation_closed) return ECANCELED;
    if (bootstrap_phase == BOOTSTRAP_STANDALONE) return EACCES;
    if (bootstrap_phase == BOOTSTRAP_READY) return EINVAL;
    bootstrap_active = 1;
    int status = ethr_mutex_lib_late_init(data ? data->reader_groups : 0,
                                         data ? data->main_threads : 0);
    if (!status) status = knytos_ethr_ts_events_start(data);
    if (!status) bootstrap_phase = BOOTSTRAP_READY;
    bootstrap_active = 0;
    return status;
}

static void **current_stack_limit(void)
{
    if (knytos_thread_is_startup()) return &startup_stack_limit;
    struct thread_record *record = knytos_tsd_get(identity_key);
    return record ? &record->stack_limit : NULL;
}

void *ethr_get_stacklimit(void)
{
    void **slot = current_stack_limit();
    return slot ? *slot : NULL;
}

int ethr_set_stacklimit(void *limit)
{
    void **slot = current_stack_limit();
    if (!slot) return EINVAL;
    /* Preserve OTP's error precedence even for a NULL replacement. */
    if (*slot) return EACCES;
    if (!limit) return EINVAL;
    *slot = limit;
    return 0;
}

int knytos_ethr_threads_init(const ethr_init_data *data)
{
    if (!knytos_thread_is_startup()) return EACCES;
    if (creation_closed) return ECANCELED;
    if (bootstrap_active || creation_active || creation_started || hooks_initialized) return EBUSY;
    create_hooks = data ? *data : (ethr_init_data) ETHR_INIT_DATA_DEFAULT_INITER;
    hooks_initialized = 1;
    return 0;
}

static void creation_require_ok(int status)
{
    if (status != KNYTOS_OK) {
        static const char message[] = "[erts] child initialization handshake failed\n";
        knytos_console_write(message, sizeof(message) - 1);
        /* Accepted work and its callback borrows remain in the record. */
        abort();
    }
}

int ethr_install_exit_handler(void (*handler)(void))
{
    if (!knytos_thread_is_startup()) return EACCES;
    if (creation_closed) return ECANCELED;
    if (bootstrap_active) return EBUSY;
    if (!handler) return EINVAL;
    size_t count = atomic_load_explicit(&exit_handler_count, memory_order_relaxed);
    if (count == EXIT_HANDLER_LIMIT) return EAGAIN;
    exit_handlers[count] = handler;
    atomic_store_explicit(&exit_handler_count, count + 1, memory_order_release);
    return 0;
}

static void run_exit_handlers(struct thread_record *record)
{
    if (record->running_exit_handlers) {
        static const char message[] = "[erts] recursive exit handler\n";
        knytos_console_write(message, sizeof(message) - 1);
        abort();
    }
    if (record->exit_handlers_done) return;
    record->running_exit_handlers = 1;
    size_t count = atomic_load_explicit(&exit_handler_count, memory_order_acquire);
    while (count) exit_handlers[--count]();
    record->running_exit_handlers = 0;
    record->exit_handlers_done = 1;
}

/* Only the named participant writes its name after entry. Startup publishes
 * before native start and retires after exact join. Readers use atomic bytes
 * and one sequence check, returning EAGAIN on overlap without spinning. */
static struct thread_name {
    atomic_uint_fast64_t sequence;
    atomic_uint_fast64_t generation;
    atomic_uchar bytes[ETHR_THR_NAME_MAX + 1];
} names[THREAD_SLOTS + 1];

static size_t bounded_name_length(const char *name)
{
    size_t length = 0;
    while (name && length <= ETHR_THR_NAME_MAX && name[length]) length++;
    return length;
}

static void publish_name(ethr_tid tid, const char *name, size_t length)
{
    struct thread_name *target = &names[tid.slot];
    uint64_t sequence = atomic_load(&target->sequence);
    if (sequence > UINT64_MAX - 2) abort();
    atomic_store(&target->sequence, sequence + 1);
    for (size_t i = 0; i <= ETHR_THR_NAME_MAX; ++i)
        atomic_store(&target->bytes[i], i < length ? (unsigned char)name[i] : 0);
    atomic_store(&target->generation, tid.generation);
    atomic_store(&target->sequence, sequence + 2);
}

int ethr_getname(ethr_tid tid, char *buffer, size_t length)
{
    if (!buffer || !length || tid.slot > THREAD_SLOTS
        || (tid.slot == 0 && tid.generation != 0)
        || (tid.slot != 0 && tid.generation == 0)) return EINVAL;
    struct thread_name *target = &names[tid.slot];
    uint64_t sequence = atomic_load(&target->sequence);
    if (sequence & 1) return EAGAIN;
    uint64_t generation = atomic_load(&target->generation);
    char snapshot[ETHR_THR_NAME_MAX + 1];
    for (size_t i = 0; i < sizeof(snapshot); ++i)
        snapshot[i] = (char)atomic_load(&target->bytes[i]);
    if (atomic_load(&target->sequence) != sequence) return EAGAIN;
    if (generation != tid.generation) return EINVAL;
    size_t needed = strlen(snapshot) + 1;
    if (length < needed) return ERANGE;
    memcpy(buffer, snapshot, needed);
    return 0;
}

void ethr_setname(char *name)
{
    size_t length = bounded_name_length(name);
    if (length > ETHR_THR_NAME_MAX) return;
    publish_name(ethr_self(), name, length);
}

static int thread_status(int status)
{
    switch (status) {
        case KNYTOS_OK: return 0;
        case KNYTOS_UNAVAILABLE:
        case KNYTOS_BUSY:
        case KNYTOS_WAIT_REJECTED: return EAGAIN;
        case KNYTOS_OVERFLOW: return EOVERFLOW;
        case KNYTOS_SHUTDOWN: return ECANCELED;
        default: return EINVAL;
    }
}

static void enter_thread(void *argument)
{
    struct thread_record *record = argument;
    if (knytos_tsd_set(identity_key, record) != KNYTOS_OK) abort();
    if (bootstrap_phase == BOOTSTRAP_READY) {
        ethr_ts_event *event = NULL;
        if (ethr_make_ts_event__(&event, 0) != 0) {
            static const char message[] = "[erts] worker thread event initialization failed\n";
            knytos_console_write(message, sizeof(message) - 1);
            /* Accepted work and prepared callback borrows remain owned by
             * the parent's exact record through terminal domain abort. */
            abort();
        }
    }
    if (record->child_init) record->child_init(record->prepared);
    atomic_store_explicit(&record->child_initialized, 1, memory_order_release);
    creation_require_ok(knytos_thread_signal(0));
    record->result = record->entry(record->argument);
    run_exit_handlers(record);
}

_Noreturn void ethr_thr_exit(void *result)
{
    struct thread_record *record = knytos_tsd_get(identity_key);
    if (!record || knytos_thread_is_startup()) abort();
    if (!atomic_load_explicit(&record->child_initialized, memory_order_acquire)) {
        static const char message[] = "[erts] thread exit during child initialization\n";
        knytos_console_write(message, sizeof(message) - 1);
        abort();
    }
    record->result = result;
    run_exit_handlers(record);
    knytos_thread_exit();
}

static int create_thread(ethr_tid *tid, void *(*entry)(void *), void *argument,
                         ethr_thr_opts *options, uint32_t processor)
{
    if (!knytos_thread_is_startup()) return EACCES;
    if (creation_closed) return ECANCELED;
    if (bootstrap_active || creation_active) return EBUSY;
    if (bootstrap_phase == BOOTSTRAP_EARLY) return EACCES;
    if (!tid || !entry) return EINVAL;
    if (options && options->suggested_stack_size != -1) return ENOTSUP;
    const char *name = options ? options->name : NULL;
    size_t name_length = bounded_name_length(name);
    if (name_length > ETHR_THR_NAME_MAX) return EINVAL;
    unsigned index = 0;
    while (index < THREAD_SLOTS && threads[index].live) index++;
    if (index == THREAD_SLOTS) return EAGAIN;
    if (next_generation == UINT64_MAX) return EOVERFLOW;
    if (!identity_key) {
        int status = knytos_tsd_key_create(&identity_key);
        if (status != KNYTOS_OK) return thread_status(status);
    }
    struct thread_record *record = &threads[index];
    creation_started = 1;
    creation_active = 1;
    *record = (struct thread_record) {
        .live = 1, .detached = options && options->detached,
        .tid = {index + 1, next_generation++},
        .entry = entry, .argument = argument,
        .child_init = create_hooks.thread_create_child_func,
    };
    atomic_init(&record->child_initialized, 0);
    publish_name(record->tid, name, name_length);
    if (create_hooks.thread_create_prepare_func)
        record->prepared = create_hooks.thread_create_prepare_func();
    int status = knytos_thread_start(record->tid.slot, processor, enter_thread, record);
    if (status == KNYTOS_OK) {
        /* The child publishes completion before posting a retained CQ hint.
         * Recheck after every unrelated wake without releasing the record. */
        while (!atomic_load_explicit(&record->child_initialized, memory_order_acquire))
            creation_require_ok(knytos_thread_wait_event());
    }
    if (create_hooks.thread_create_parent_func)
        create_hooks.thread_create_parent_func(record->prepared);
    record->prepared = NULL;
    if (status != KNYTOS_OK) {
        publish_name((ethr_tid) {record->tid.slot, 0}, NULL, 0);
        *record = (struct thread_record) {0};
        creation_active = 0;
        return thread_status(status);
    }
    *tid = record->tid;
    creation_active = 0;
    return 0;
}

int ethr_thr_create(ethr_tid *tid, void *(*entry)(void *), void *argument, ethr_thr_opts *options)
{
    return create_thread(tid,entry,argument,options,1);
}

#ifdef ERTS_KNYTOS_SMP_PROBE
int knytos_smp_thr_create(ethr_tid *tid, void *(*entry)(void *), void *argument,
                          ethr_thr_opts *options, uint32_t processor)
{
    /* Explicit internal scheduler placement. All accepted callback/argument
     * borrows and the exact native thread remain in the existing roster. */
    if (processor > 1) return EINVAL;
    return create_thread(tid,entry,argument,options,processor);
}
#endif

int ethr_equal_tids(ethr_tid first, ethr_tid second)
{
    return first.slot == second.slot && first.generation == second.generation;
}

int ethr_thr_join(ethr_tid tid, void **result)
{
    if (!knytos_thread_is_startup()) return EACCES;
    if (bootstrap_active || creation_active) return EBUSY;
    if (!tid.slot || tid.slot > THREAD_SLOTS) return EINVAL;
    struct thread_record *record = &threads[tid.slot - 1];
    if (!record->live || record->detached || !ethr_equal_tids(record->tid, tid)) return EINVAL;
    int status = knytos_thread_join(tid.slot);
    if (status != KNYTOS_OK) return thread_status(status);
    if (result) *result = record->result;
    publish_name((ethr_tid) {tid.slot, 0}, NULL, 0);
    *record = (struct thread_record) {0};
    return 0;
}

int ethr_thr_detach(ethr_tid tid)
{
    if (!knytos_thread_is_startup()) return EACCES;
    if (bootstrap_active || creation_active) return EBUSY;
    if (!tid.slot || tid.slot > THREAD_SLOTS) return EINVAL;
    struct thread_record *record = &threads[tid.slot - 1];
    if (!record->live || record->detached || !ethr_equal_tids(record->tid, tid)) return EINVAL;
    record->detached = 1;
    return 0;
}

int knytos_ethr_threads_shutdown(void)
{
    if (!knytos_thread_is_startup()) return EACCES;
    if (bootstrap_active || creation_active) return EBUSY;
    creation_closed = 1;
    for (unsigned i = 0; i < THREAD_SLOTS; ++i) {
        struct thread_record *record = &threads[i];
        if (!record->live) continue;
        int status = knytos_thread_join(record->tid.slot);
        if (status != KNYTOS_OK) return thread_status(status);
        publish_name((ethr_tid) {record->tid.slot, 0}, NULL, 0);
        *record = (struct thread_record) {0};
    }
    return 0;
}

ethr_tid ethr_self(void)
{
    if (knytos_thread_is_startup()) return (ethr_tid) {0, 0};
    struct thread_record *record = knytos_tsd_get(identity_key);
    if (!record) abort();
    return record->tid;
}
