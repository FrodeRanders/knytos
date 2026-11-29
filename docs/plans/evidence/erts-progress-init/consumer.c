#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_thr_progress.h"
#include "erl_thr_queue.h"
#include "erts_alloc_bootstrap.h"
#include "erts_poll_native.h"
#include "erts_progress_native.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile check_io)(void) = erts_knytos_init_check_io;
static void (*volatile initialize)(void) = erts_knytos_init_progress;
static void (*volatile core)(int,int,int) = erts_thr_progress_init;
static void (*volatile queue)(void) = erts_thr_q_init;
static ErtsThrPrgrDelayHandle (*volatile delay)(void) = erts_thr_progress_unmanaged_delay__;
static void (*volatile resume)(ErtsThrPrgrDelayHandle) = erts_thr_progress_unmanaged_continue__;
static int (*volatile snapshot)(struct erts_knytos_progress_snapshot*) = erts_knytos_progress_snapshot;
int main(void) { return !bootstrap || !check_io || !initialize || !core || !queue || !delay || !resume || !snapshot; }
