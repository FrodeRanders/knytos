#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_process.h"
#include "erl_check_io.h"
static void (*volatile io)(struct erts_poll_thread*,ErtsMonotonicTime,bool)=erts_check_io;
static struct erts_poll_thread *(*volatile create)(int,ErtsThrPrgrData*)=erts_create_pollset_thread;
int main(void) {return !io||!create;}
