#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_thr_progress.h"
#include "erl_time.h"
#include "erts_poll_native.h"
#include "erts_early_init.h"
#include "erts_time_core.h"
static int (*volatile early)(int*,char**) = erts_knytos_early_init;
static void (*volatile initialize)(int,ErtsTimeWarpMode) = erts_init_time;
static ErtsMonotonicTime (*volatile read_time)(ErtsSchedulerData*) = erts_get_monotonic_time;
static int (*volatile poll)(ErtsPollSet*,ErtsPollResFd*,int*,ErtsThrPrgrData*,ErtsMonotonicTime) = erts_poll_wait;
static int (*volatile snapshot)(struct erts_knytos_time_snapshot*) = erts_knytos_time_snapshot;
int main(void) { return !early || !initialize || !read_time || !poll || !snapshot; }
