/* Upstream QEMU conversion; see source identity in result.json. */
#include <stdint.h>
#include <limits.h>
#define SCALE_MS 1000000
#define DIV_ROUND_UP(n,d) (((n)+(d)-1)/(d))
#define MIN(a,b) ((a)<(b)?(a):(b))
int qemu_timeout_ns_to_ms(int64_t ns)
{
    int64_t ms;
    if (ns < 0) {
        return -1;
    }

    if (!ns) {
        return 0;
    }

    /* Always round up, because it's better to wait too long than to wait too
     * little and effectively busy-wait
     */
    ms = DIV_ROUND_UP(ns, SCALE_MS);

    /* To avoid overflow problems, limit this to 2^31, i.e. approx 25 days */
    return MIN(ms, INT32_MAX);
}
