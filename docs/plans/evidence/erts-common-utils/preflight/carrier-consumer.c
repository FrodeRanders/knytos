#include "config.h"
#include "sys.h"
#include "global.h"
#define GET_ERL_AF_ALLOC_IMPL
#include "erl_afit_alloc.h"
static Allctr_t *(*volatile start)(AFAllctr_t*,AFAllctrInit_t*,AllctrInit_t*)=erts_afalc_start;
int main(void){return !start;}
