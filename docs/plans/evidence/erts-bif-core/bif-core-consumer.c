#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_bif_core.h"
#include "erts_table_core.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static void (*volatile tables)(void)=erts_knytos_init_table_core;
static void (*volatile init)(void)=erts_knytos_init_bif_core;
static void (*volatile flavor)(char*,unsigned)=os_flavor;
static const void *(*volatile trap)(unsigned)=erts_knytos_bif_trap;
static int (*volatile openlib)(const char*,void**,ErtsSysDdllError*)=erts_sys_ddll_open;
static int (*volatile sym)(void*,const char*,void**,ErtsSysDdllError*)=erts_sys_ddll_sym2;
static int (*volatile close_lib)(void*,ErtsSysDdllError*)=erts_sys_ddll_close2;
int main(void){return !atoms || !tables || !init || !flavor || !trap || !openlib || !sym || !close_lib;}
