#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_process.h"
#include "erl_check_io.h"
#include "erts_alloc_bootstrap.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static void (*volatile io)(int*,char**) = erts_init_check_io;
int main(void) { return !bootstrap || !io; }
