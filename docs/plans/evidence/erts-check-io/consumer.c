#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_thr_progress.h"
#include "erl_check_io.h"
#include "erts_alloc_bootstrap.h"
#include "erts_poll_native.h"
_Static_assert(sizeof(ErtsSysFdType)==8,"native source identity width");
#if defined(UNIX) || defined(__WIN32__) || ERTS_POLL_USE_SELECT || ERTS_POLL_USE_POLL || ERTS_POLL_USE_KERNEL_POLL
#error "foreign native poll backend selection"
#endif
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile initialize)(int*,char**) = erts_init_check_io;
static void (*volatile poll_init)(int*) = erts_poll_init;
static ErtsPollSet *(*volatile create)(int) = erts_poll_create_pollset;
static ErtsPollEvents (*volatile control)(ErtsPollSet*,ErtsSysFdType,ErtsPollOp,ErtsPollEvents,int*) = erts_poll_control;
static int (*volatile wait_poll)(ErtsPollSet*,ErtsPollResFd*,int*,ErtsThrPrgrData*,ErtsMonotonicTime) = erts_poll_wait;
static void (*volatile interrupt)(ErtsPollSet*,int) = erts_poll_interrupt;
static int (*volatile max_fds)(void) = erts_poll_max_fds;
static void (*volatile poll_info)(ErtsPollSet*,ErtsPollInfo*) = erts_poll_info;
static void (*volatile selected)(ErtsPollSet*,ErtsPollEvents*,int) = erts_poll_get_selected_events;
static struct erts_poll_thread *(*volatile associate)(int,ErtsThrPrgrData*) = erts_create_pollset_thread;
static void (*volatile common_interrupt)(struct erts_poll_thread*,int) = erts_check_io_interrupt;
int main(void) { return !bootstrap || !initialize || !poll_init || !create || !control || !wait_poll || !interrupt || !max_fds || !poll_info || !selected || !associate || !common_interrupt; }
