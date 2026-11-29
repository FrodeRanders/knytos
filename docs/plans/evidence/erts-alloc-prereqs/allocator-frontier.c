#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_alloc.h"
static void (*volatile initialize)(int*,char**,ErtsAllocInitOpts*) = erts_alloc_init;
int main(void) { return !initialize; }
