#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_alloc_bootstrap.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#include "erts_sys_env.h"
#include "erts_sys_init.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile progress)(void) = erts_knytos_init_progress;
static void (*volatile late)(void) = erts_knytos_late_startup;
static void (*volatile args)(int*,char**) = erl_sys_args;
static void (*volatile init)(void) = erl_sys_init;
static void (*volatile floating)(void) = erts_sys_init_float;
static int (*volatile parse)(char*,double*) = sys_chars_to_double;
static int (*volatile format)(double,char*,size_t,size_t) = sys_double_to_chars_ext;
int main(void) { return !bootstrap || !progress || !late || !args || !init || !floating || !parse || !format; }
