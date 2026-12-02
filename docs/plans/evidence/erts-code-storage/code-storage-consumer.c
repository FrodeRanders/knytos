#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_bif_core.h"
#include "erts_code_storage.h"
extern void init_load(void);
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static void (*volatile prerequisite)(void)=erts_knytos_init_bif_core;
static void (*volatile init)(void)=init_load;
static const ErtsCodeMFA *(*volatile lookup)(ErtsCodePtr)=erts_find_function_from_pc;
static int (*volatile snapshot)(struct erts_knytos_code_storage_snapshot*)=erts_knytos_code_storage_snapshot;
int main(void){return !atoms || !prerequisite || !init || !lookup || !snapshot;}
