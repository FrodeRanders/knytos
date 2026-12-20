#include <stdint.h>
enum {QEMU_CLOCK_REALTIME,QEMU_CLOCK_VIRTUAL};
int64_t qemu_clock_get_ns(int);
int qemu_timeout_ns_to_ms(int64_t);
