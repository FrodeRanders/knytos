#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_alloc.h"
static void (*volatile initialize)(int*,char**,ErtsAllocInitOpts*) = erts_alloc_init;
static void (*volatile exit_now)(int,const char*,...) = erts_exit;
static void (*volatile flush_exit)(int,char*,...) = erts_flush_exit;
static void (*volatile epilogue)(int) = erts_exit_epilogue;
int main(void) { return !initialize || !exit_now || !flush_exit || !epilogue; }
