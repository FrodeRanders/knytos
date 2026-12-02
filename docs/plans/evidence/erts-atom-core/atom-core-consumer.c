#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_atom_core.h"
#include "atom.h"
#include "erl_bits.h"
static int (*volatile early)(int*,char**) = erts_knytos_early_init;
static void (*volatile foundation)(void) = erts_knytos_init_vm_foundation;
static void (*volatile process)(int,int,int) = erts_knytos_init_process_core;
static void (*volatile atoms)(void) = init_atom_table;
static Eterm (*volatile put)(const byte*,Sint,ErtsAtomEncoding,int) = erts_atom_put;
static int (*volatile get)(const char*,Uint,Eterm*,ErtsAtomEncoding) = erts_atom_get;
static Eterm (*volatile binary)(ErtsHeapFactory*,Uint,Uint,const byte*) = erts_hfact_new_binary_from_data;
static int (*volatile snapshot)(struct erts_knytos_atom_snapshot*) = erts_knytos_atom_core_snapshot;
int main(void) { return !early || !foundation || !process || !atoms || !put || !get || !binary || !snapshot; }
