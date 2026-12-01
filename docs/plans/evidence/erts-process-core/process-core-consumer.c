#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
static int (*volatile early)(int*,char**) = erts_knytos_early_init;
static void (*volatile foundation)(void) = erts_knytos_init_vm_foundation;
static void (*volatile process)(int,int,int) = erts_knytos_init_process_core;
static int (*volatile snapshot)(struct erts_knytos_process_snapshot*) = erts_knytos_process_core_snapshot;
int main(void) { return !early || !foundation || !process || !snapshot; }
