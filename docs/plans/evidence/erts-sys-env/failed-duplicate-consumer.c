#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#include "erts_sys_env.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile progress)(void) = erts_knytos_init_progress;
static void (*volatile late)(void) = erts_knytos_late_startup;
static void (*volatile args)(int*,char**) = erl_sys_args;
static void (*volatile init)(void) = erts_sys_env_init;
static void (*volatile clear)(erts_osenv_t*) = erts_osenv_clear;
static void (*volatile merge)(erts_osenv_t*,const erts_osenv_t*,int) = erts_osenv_merge;
static int (*volatile put)(erts_osenv_t*,const erts_osenv_data_t*,const erts_osenv_data_t*) = erts_osenv_put_native;
static int (*volatile get)(const erts_osenv_t*,const erts_osenv_data_t*,erts_osenv_data_t*) = erts_osenv_get_native;
static int (*volatile unset)(erts_osenv_t*,const erts_osenv_data_t*) = erts_osenv_unset_native;
static int (*volatile global_put)(char*,char*) = erts_sys_explicit_8bit_putenv;
static int (*volatile global_get)(char*,char*,size_t*) = erts_sys_explicit_8bit_getenv;
static int (*volatile host_get)(const char*,char*,size_t*) = erts_sys_explicit_host_getenv;
static const erts_osenv_t *(*volatile rlock)(void) = erts_sys_rlock_global_osenv;
static erts_osenv_t *(*volatile rwlock)(void) = erts_sys_rwlock_global_osenv;
static void (*volatile runlock)(void) = erts_sys_runlock_global_osenv;
static void (*volatile rwunlock)(void) = erts_sys_rwunlock_global_osenv;
int main(void) { return !bootstrap || !progress || !late || !args || !init || !clear || !merge || !put || !get || !unset || !global_put || !global_get || !host_get || !rlock || !rwlock || !runlock || !rwunlock; }
