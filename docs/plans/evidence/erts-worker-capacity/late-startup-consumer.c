#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_cpu_topology.h"
#include "erl_flxctr.h"
#include "erl_msacc.h"
#include "erts_alloc_bootstrap.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#if !defined(ERTS_ENABLE_MSACC) || ERTS_ENABLE_MSACC != 1
#error "actual disabled-by-default microstate early setup required"
#endif
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile progress)(void) = erts_knytos_init_progress;
static void (*volatile initialize)(void) = erts_knytos_late_startup;
static void (*volatile topology)(int,int*,int,int*,int,int*,int) = erts_early_init_cpu_topology;
static void (*volatile counters)(int) = erts_flxctr_setup;
static void (*volatile microstates)(void) = erts_msacc_early_init;
static int (*volatile late_thread)(ethr_late_init_data*) = ethr_late_init;
static uint32_t (*volatile slot_capacity)(void) = knytos_thread_slot_capacity;
static int (*volatile snapshot)(struct erts_knytos_late_snapshot*) = erts_knytos_late_snapshot;
int main(void) { return !bootstrap || !progress || !initialize || !topology || !counters || !microstates || !late_thread || !snapshot || !slot_capacity; }
