#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_nfunc_sched.h"
#include "erts_code_lifecycle.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
static ErtsNativeFunc *(*volatile create)(Process*,int)=erts_new_proc_nfunc;
static void (*volatile destroy)(Process*)=erts_destroy_nfunc;
static void (*volatile metadata)(unsigned)=erts_knytos_init_code_lifecycle;
int main(void){return !atoms || !init || !fini || !create || !destroy || !metadata;}
