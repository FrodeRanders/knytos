#include "config.h"
#include "sys.h"
#include "global.h"
#include "erts_trace_metadata.h"
static void (*volatile init)(void)=erts_knytos_init_trace_metadata;
static int (*volatile lookup)(uintptr_t)=erts_knytos_trace_has_module;
static int (*volatile snapshot)(struct erts_knytos_trace_snapshot*)=erts_knytos_trace_metadata_snapshot;
int main(void){return !init || !lookup || !snapshot;}
