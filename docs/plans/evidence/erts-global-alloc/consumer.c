#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_alloc.h"
#include "erl_sched_spec_pre_alloc.h"
#include "erts_alloc_bootstrap.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static int (*volatile prefix)(int*,char**) = erts_knytos_early_allocator_prefix;
static void (*volatile initialize)(int*,char**,ErtsAllocInitOpts*) = erts_alloc_init;
static erts_sspa_data_t *(*volatile preallocate)(size_t,int,int,const char*) = erts_sspa_create;
int main(void) { return !bootstrap || !prefix || !initialize || !preallocate; }
