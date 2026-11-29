#include "config.h"
#include "erl_nif.h"
#include "sys.h"
#include "global.h"
#define GET_ERL_AF_ALLOC_IMPL
#include "erl_afit_alloc.h"
static void *(*volatile allocate)(ErtsAlcType_t,void*,Uint) = erts_alcu_alloc_ts;
static void *(*volatile resize)(ErtsAlcType_t,void*,void*,Uint) = erts_alcu_realloc_ts;
static void (*volatile release)(ErtsAlcType_t,void*,void*) = erts_alcu_free_ts;
static void (*volatile assertion)(const char*,const char*,const char*,int) = erl_assert_error;
int main(void) { return !allocate || !resize || !release || !assertion; }
