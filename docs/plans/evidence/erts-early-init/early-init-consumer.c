#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_db.h"
#include "dist.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
static int (*volatile initialize)(int*,char**) = erts_knytos_early_init;
static int (*volatile snapshot)(struct erts_knytos_early_snapshot*) = erts_knytos_early_snapshot;
static const char *const *(*volatile profile)(unsigned*) = erts_knytos_early_profile;
int main(void) { return !initialize || !snapshot || !profile || erts_ets_realloc_always_moves
    || erts_ets_always_compress || !erts_dist_buf_busy_limit; }
