#include "config.h"
#include "sys.h"
#include "global.h"
#include "export.h"
#include "module.h"
#include "erl_record.h"
#include "erl_message.h"
#include "erts_table_core.h"
extern const Export *erts_find_export_entry(Eterm,Eterm,unsigned,ErtsCodeIndex);
extern const ErtsRecordEntry *erts_record_find_entry(Eterm,Eterm,ErtsCodeIndex);
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static void (*volatile init)(void)=erts_knytos_init_table_core;
static const Export *(*volatile export_lookup)(Eterm,Eterm,unsigned,ErtsCodeIndex)=erts_find_export_entry;
static const ErtsRecordEntry *(*volatile rec)(Eterm,Eterm,ErtsCodeIndex)=erts_record_find_entry;
static Module *(*volatile mod)(Eterm,ErtsCodeIndex)=erts_get_module;
static void *(*volatile msg)(void)=erts_alloc_message_ref;
static void (*volatile freemsg)(void*)=erts_free_message_ref;
int main(void){return !atoms || !init || !export_lookup || !rec || !mod || !msg || !freemsg;}
