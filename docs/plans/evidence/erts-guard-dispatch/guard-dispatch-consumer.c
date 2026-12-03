#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_bif_table.h"
static const ErtsUBif *volatile guards=erts_u_bifs;
static Export *volatile traps=bif_trap_exports__;
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
int main(void){return !guards || !traps || !init || !fini;}
