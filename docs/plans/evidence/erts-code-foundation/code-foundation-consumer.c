#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_code_foundation.h"
static int (*volatile early)(int*,char**) = erts_knytos_early_init;
static void (*volatile foundation)(void) = erts_knytos_init_vm_foundation;
static void (*volatile process)(int,int,int) = erts_knytos_init_process_core;
static void (*volatile post)(void) = erts_knytos_init_code_foundation;
static int (*volatile snapshot)(struct erts_knytos_code_snapshot*) = erts_knytos_code_foundation_snapshot;
int main(void) { return !early || !foundation || !process || !post || !snapshot; }
