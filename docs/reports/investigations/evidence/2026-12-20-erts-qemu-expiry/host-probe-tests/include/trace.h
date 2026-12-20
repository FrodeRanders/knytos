#include <stdbool.h>
#include <stdint.h>
#define TRACE_KNYTOS_MAIN_POLL 1
#define TRACE_KNYTOS_VTIMER_EXPIRY 2
bool test_trace_enabled(int);
#define trace_event_get_state(id) test_trace_enabled(id)
void trace_knytos_main_poll(uint64_t,int64_t,int,int64_t,int64_t,int64_t,int64_t,int,int,unsigned);
void trace_knytos_vtimer_expiry(uint64_t,uint32_t,uint64_t,uint64_t,uint64_t,int64_t,int64_t,int64_t,int64_t,unsigned);
