#include "config.h"
#include "sys.h"
#include "global.h"
#include "bif.h"
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
static Uint (*volatile memory)(Process*,int)=erts_process_memory;
static Eterm (*volatile tuple)(Process*,Eterm*,ErtsCodePtr)=make_tuple_3;
static Eterm (*volatile set)(Process*,Eterm*,ErtsCodePtr)=setelement_3;
static Eterm (*volatile list)(Process*,Eterm*,ErtsCodePtr)=list_to_tuple_1;
static void (*volatile trap)(Export*,Eterm,Eterm,Uint,Eterm(*)(BIF_ALIST))=erts_init_trap_export;
int main(void){return !init || !fini || !memory || !tuple || !set || !list || !trap;}
