/* SPDX-License-Identifier: Apache-2.0 */
#ifdef HAVE_CONFIG_H
#include "config.h"
#endif
#include "sys.h"
#include "global.h"
#include "erl_osenv.h"
#include "erl_alloc.h"
#include "erts_late_startup.h"
#include "erts_sys_env.h"
#include "knytos.h"
#include <stdatomic.h>

/* Runtime-lifetime owner. A rejected preparation retains this entire graph;
 * no partial lock/key replacement or emergency-path destruction is allowed. */
static erts_osenv_t global_env;
static erts_rwmtx_t env_lock;
static atomic_uint env_phase, args_ready;

int erts_knytos_sys_env_ready(void)
{ return atomic_load_explicit(&env_phase, memory_order_acquire) == 2; }
int erts_knytos_sys_args_ready(void)
{ return atomic_load_explicit(&args_ready, memory_order_acquire) == 1; }
unsigned erts_knytos_sys_env_phase(void)
{ return knytos_thread_is_startup() ? atomic_load_explicit(&env_phase, memory_order_acquire) : UINT_MAX; }

static void require_env(void)
{
    if (!erts_knytos_sys_env_ready())
        erts_thr_fatal_error(EINVAL, "access native environment");
}

void *erts_knytos_env_alloc(Uint size)
{ return erts_alloc_fnf(ERTS_ALC_T_ENVIRONMENT, size); }

void erts_sys_env_init(void)
{
    if (!knytos_thread_is_startup())
        erts_thr_fatal_error(EINVAL, "initialize native environment");
    if (!erts_knytos_late_startup_ready()
        || atomic_load_explicit(&env_phase, memory_order_acquire))
        erts_thr_fatal_error(EINVAL, "initialize native environment");
    atomic_store_explicit(&env_phase, 1, memory_order_release);
    erts_rwmtx_init(&env_lock, "environ", NIL,
        ERTS_LOCK_FLAGS_PROPERTY_STATIC | ERTS_LOCK_FLAGS_CATEGORY_GENERIC);
    erts_osenv_init(&global_env);
    /* Copy the original validated launch-manifest values, not mutable libc
     * environ. The C ABI retains the immutable source for the domain lifetime. */
    uint32_t count = knytos_environment_count();
    if (count > ERTS_KNYTOS_ENV_ENTRY_LIMIT)
        erts_thr_fatal_error(EINVAL, "import native environment");
    for (uint32_t i = 0; i < count; ++i) {
        struct knytos_environment_entry entry;
        if (knytos_environment_entry(i, &entry) != KNYTOS_OK
            || entry.key_length > ERTS_KNYTOS_ENV_KEY_LIMIT
            || entry.value_length > ERTS_KNYTOS_ENV_VALUE_LIMIT)
            erts_thr_fatal_error(EINVAL, "import native environment");
        erts_osenv_data_t key = {(Sint)entry.key_length, (void *)entry.key};
        erts_osenv_data_t value = {(Sint)entry.value_length, (void *)entry.value};
        if (erts_osenv_put_native(&global_env, &key, &value) != 1)
            erts_thr_fatal_error(ENOMEM, "import native environment");
    }
    atomic_store_explicit(&env_phase, 2, memory_order_release);
}

void erl_sys_args(int *argc, char **argv)
{
    if (!knytos_thread_is_startup())
        erts_thr_fatal_error(EINVAL, "prepare native system arguments");
    if (!argc || !argv || *argc < 1 || *argc > 128
        || atomic_load_explicit(&args_ready, memory_order_acquire))
        erts_thr_fatal_error(EINVAL, "prepare native system arguments");
    for (int i = 0; i < *argc; ++i) {
        if (!argv[i] || strnlen(argv[i], 4097) > 4096)
            erts_thr_fatal_error(EINVAL, "prepare native system arguments");
    }
    if (argv[*argc])
        erts_thr_fatal_error(EINVAL, "prepare native system arguments");
    erts_sys_env_init();
    atomic_store_explicit(&args_ready, 1, memory_order_release);
}

const erts_osenv_t *erts_sys_rlock_global_osenv(void)
{ require_env(); erts_rwmtx_rlock(&env_lock); return &global_env; }
erts_osenv_t *erts_sys_rwlock_global_osenv(void)
{ require_env(); erts_rwmtx_rwlock(&env_lock); return &global_env; }
void erts_sys_runlock_global_osenv(void)
{ require_env(); erts_rwmtx_runlock(&env_lock); }
void erts_sys_rwunlock_global_osenv(void)
{ require_env(); erts_rwmtx_rwunlock(&env_lock); }

static int bounded_length(const char *text, size_t bound, Sint *length)
{
    if (!text) return 0;
    size_t size = strnlen(text, bound + 1);
    if (size > bound) return 0;
    *length = (Sint)size;
    return 1;
}

int erts_sys_explicit_8bit_putenv(char *key, char *value)
{
    erts_osenv_data_t k, v;
    if (!bounded_length(key, ERTS_KNYTOS_ENV_KEY_LIMIT, &k.length)
        || !bounded_length(value, ERTS_KNYTOS_ENV_VALUE_LIMIT, &v.length)) return -1;
    k.data = key; v.data = value;
    erts_osenv_t *env = erts_sys_rwlock_global_osenv();
    int status = erts_osenv_put_native(env, &k, &v);
    erts_sys_rwunlock_global_osenv();
    return status;
}

int erts_sys_explicit_8bit_getenv(char *key, char *value, size_t *size)
{
    erts_osenv_data_t k, v;
    if (!size || !bounded_length(key, ERTS_KNYTOS_ENV_KEY_LIMIT, &k.length)
        || !k.length || memchr(key, '=', k.length)
        || !value || !*size) return -1;
    k.data = key; v.data = value; v.length = (Sint)MIN(*size - 1, (size_t)ERTS_KNYTOS_ENV_VALUE_LIMIT);
    const erts_osenv_t *env = erts_sys_rlock_global_osenv();
    int status = erts_osenv_get_native(env, &k, &v);
    erts_sys_runlock_global_osenv();
    if (status == 1) value[v.length] = '\0';
    /* Preserve upstream return codes; only native success changes size.
     * Rejection/absence preserve both caller outputs on this native boundary. */
    if (status == 1) *size = (size_t)v.length;
    return status;
}

int erts_sys_explicit_host_getenv(const char *key, char *value, size_t *size)
{
    Sint length;
    if (!size || !bounded_length(key, ERTS_KNYTOS_ENV_KEY_LIMIT, &length)
        || !length || memchr(key, '=', length)) return -1;
    uint32_t count = knytos_environment_count();
    for (uint32_t i = 0; i < count; ++i) {
        struct knytos_environment_entry entry;
        if (knytos_environment_entry(i, &entry) != KNYTOS_OK) return -1;
        if (entry.key_length == (size_t)length && !memcmp(key, entry.key, length)) {
            if (!value || entry.value_length >= *size) {
                *size = entry.value_length + 1;
                return -1;
            }
            if (entry.value_length) memcpy(value, entry.value, entry.value_length);
            value[entry.value_length] = 0;
            *size = entry.value_length;
            return 1;
        }
    }
    return 0;
}
