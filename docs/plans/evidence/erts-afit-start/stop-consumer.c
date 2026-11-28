#include "config.h"
#include "sys.h"
#include "global.h"
#define GET_ERL_ALLOC_UTIL_IMPL
#include "erl_alloc_util.h"
static void (*volatile stop)(Allctr_t*) = erts_alcu_stop;
int main(void) {return !stop;}
