#include "config.h"
#include "sys.h"
#include "global.h"
#include "beam_load.h"
#include "erts_code_lifecycle.h"
static void (*volatile init)(unsigned)=erts_knytos_init_code_lifecycle;
static Uint (*volatile get)(void)=erts_get_outstanding_system_requests_limit;
static Uint (*volatile set)(Uint)=erts_set_outstanding_system_requests_limit;
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
int main(void){return !init || !get || !set || !atoms;}
