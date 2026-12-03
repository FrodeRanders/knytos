#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_iolist.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static int (*volatile size)(Eterm,ErlDrvSizeT*)=erts_iolist_size;
static ErlDrvSizeT (*volatile copy)(Eterm,char*,ErlDrvSizeT)=erts_iolist_to_buf;
int main(void){return !atoms || !size || !copy;}
