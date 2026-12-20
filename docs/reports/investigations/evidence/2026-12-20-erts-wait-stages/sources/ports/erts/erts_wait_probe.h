/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_WAIT_PROBE_H
#define KNYTOS_ERTS_WAIT_PROBE_H
#include <stdbool.h>
#include <stdint.h>

enum { KNYTOS_WAIT_PROBE_CAPACITY = 128, KNYTOS_WAIT_PROBE_LIMIT = 65536 };
#define KNYTOS_WAIT_PROBE_MAX_NS UINT64_C(10000000)
/* Diagnostic scalar observations only. No event, waiter or capability is
 * retained. Publication is best-effort; snapshots identify unavailable slots. */
bool knytos_erts_wait_probe_accepting(void);
int knytos_erts_wait_probe_record(uint64_t requested_ns, uint64_t rounded_ms,
                                uint64_t elapsed_ns, int status);
/* Sole startup/poller caller, outside ERTS locks/progress participation.
 * Errors require the controller's terminal-retention policy, never retry. */
int knytos_erts_wait_probe_report(uint64_t sequence);
#endif
