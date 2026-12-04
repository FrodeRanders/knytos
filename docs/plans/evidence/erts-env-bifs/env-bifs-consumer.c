#include "config.h"
#include "sys.h"
#include "global.h"
#include "bif.h"
static BifFunction volatile roots[]={os_env_0,os_getenv_1,os_putenv_2,os_unsetenv_1,os_timestamp_0,os_getpid_0,os_set_signal_2};
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
int main(void){return !roots[0] || !init || !fini;}
