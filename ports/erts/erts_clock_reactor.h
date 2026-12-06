/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_CLOCK_REACTOR_H
#define KNYTOS_ERTS_CLOCK_REACTOR_H
#include <stdint.h>

/* Sole startup/poller caller, outside ERTS locks. Calls which can block must
 * bracket managed poll participation with prepare_wait/finalize_wait. Copied
 * samples carry no capability authority. Errors require terminal retention.
 * BUSY publication retains the same prepared sample for at most four attempts;
 * neither an RPC nor an accepted mutation is replayed. */
int knytos_erts_clock_reactor_start(uint64_t max_age_ns, uint64_t interval_ns);
int knytos_erts_clock_reactor_step(void);
/* Cap a native CQ wait against the next absolute policy deadline. -1 means
 * infinite; zero stays nonblocking. Output is unchanged on error. */
int knytos_erts_clock_reactor_timeout(int64_t requested_ms, int64_t *output);
#endif
