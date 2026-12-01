#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erl_bif_unique.h"
static int (*volatile early)(int*,char**) = erts_knytos_early_init;
static void (*volatile foundation)(void) = erts_knytos_init_vm_foundation;
static void (*volatile ref)(Uint32*) = erts_make_ref_in_array;
static Sint64 (*volatile unique)(void) = erts_raw_get_unique_monotonic_integer;
int main(void) { return !early || !foundation || !ref || !unique; }
