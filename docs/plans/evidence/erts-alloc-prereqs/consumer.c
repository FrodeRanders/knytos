#include "config.h"
#include "sys.h"
#include "global.h"
#define GET_ERL_BF_ALLOC_IMPL
#include "erl_bestfit_alloc.h"
#define GET_ERL_GF_ALLOC_IMPL
#include "erl_goodfit_alloc.h"
#include "erl_hl_timer.h"
#include "erl_sched_spec_pre_alloc.h"
static Allctr_t *(*volatile best)(BFAllctr_t*,BFAllctrInit_t*,AllctrInit_t*) = erts_bfalc_start;
static Allctr_t *(*volatile good)(GFAllctr_t*,GFAllctrInit_t*,AllctrInit_t*) = erts_gfalc_start;
static void (*volatile stop)(Allctr_t*) = erts_alcu_stop;
static size_t (*volatile timer_size)(ErtsAlcType_t) = erts_timer_type_size;
static erts_sspa_data_t *(*volatile preallocate)(size_t,int,int,const char*) = erts_sspa_create;
int main(void) { return !best || !good || !stop || !timer_size || !preallocate; }
