#include "config.h"
#include "sys.h"
#include "global.h"
#include "bif.h"
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
static int (*volatile bound)(Process*)=erts_check_copy_literals_gc_need_max_reds;
static int (*volatile scan)(Process*,int*,char*,Uint)=erts_check_copy_literals_gc_need;
static Eterm (*volatile tuple)(Process*,Eterm*,ErtsCodePtr)=make_tuple_2;
static Eterm *(*volatile fragment)(Process*,Uint,Uint)=erts_heap_alloc;
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
int main(void){return !init || !fini || !bound || !scan || !tuple || !fragment || !atoms;}
