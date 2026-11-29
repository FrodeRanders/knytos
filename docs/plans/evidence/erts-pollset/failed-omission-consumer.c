#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_alloc.h"
#include "erl_driver.h"
#include "knytos.h"
#include "safe_hash.h"
#include "erl_sched_spec_pre_alloc.h"
#include "erts_alloc_bootstrap.h"
static void (*volatile bootstrap)(void) = erts_knytos_bootstrap_allocators;
static int (*volatile prefix)(int*,char**) = erts_knytos_early_allocator_prefix;
static void (*volatile initialize)(int*,char**,ErtsAllocInitOpts*) = erts_alloc_init;
static erts_sspa_data_t *(*volatile preallocate)(size_t,int,int,const char*) = erts_sspa_create;
static void (*volatile cache)(void) = erts_errno_init;
static void (*volatile lock)(void) = erts_errno_late_init;
static char *(*volatile lookup)(int) = erl_errno_id;
static void *(*volatile find)(SafeHash*,void*) = safe_hash_get;
static SafeHash *(*volatile registry)(ErtsAlcType_t,SafeHash*,char*,erts_lock_flags_t,int,SafeHashFunctions) = safe_hash_init;
static int32_t (*volatile poll_create)(struct knytos_pollset**) = knytos_pollset_create;
static int32_t (*volatile poll_timer)(struct knytos_pollset*,uint64_t,uint64_t*) = knytos_pollset_timer;
static int32_t (*volatile poll_wait)(struct knytos_pollset*,int64_t,struct knytos_poll_result*) = knytos_pollset_wait;
static int32_t (*volatile poll_cancel)(struct knytos_pollset*,uint64_t) = knytos_pollset_cancel;
static int32_t (*volatile poll_interrupt)(const struct knytos_pollset*,uint32_t) = knytos_pollset_interrupt;
static int32_t (*volatile poll_destroy)(struct knytos_pollset*) = knytos_pollset_destroy;
int main(void) { return !poll_create || !poll_timer || !poll_wait || !poll_cancel || !poll_interrupt || !poll_destroy || !find || !registry || !cache || !lock || !lookup || !bootstrap || !prefix || !initialize || !preallocate; }
