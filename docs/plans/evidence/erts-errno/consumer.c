#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_alloc.h"
#include "erl_driver.h"
#include "erl_sched_spec_pre_alloc.h"
#include "erts_alloc_bootstrap.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static int (*volatile prefix)(int*,char**) = erts_knytos_early_allocator_prefix;
static void (*volatile initialize)(int*,char**,ErtsAllocInitOpts*) = erts_alloc_init;
static erts_sspa_data_t *(*volatile preallocate)(size_t,int,int,const char*) = erts_sspa_create;
static void (*volatile cache)(void) = erts_errno_init;
static void (*volatile lock)(void) = erts_errno_late_init;
static char *(*volatile lookup)(int) = erl_errno_id;
int main(void) { return !cache || !lock || !lookup || !bootstrap || !prefix || !initialize || !preallocate; }
