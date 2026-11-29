/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_PROGRESS_NATIVE_H
#define KNYTOS_ERTS_PROGRESS_NATIVE_H

#include <stdint.h>

/* Startup constructs the real common roster and queue allocator once, after
 * allocator/errno and check-I/O initialization. It registers no participant.
 * Complete backing remains runtime-owned; no progress/retirement is invented. */
void erts_knytos_init_progress(void);
/* Acquire publication of the common progress core. Queue readiness is separate.
 * Construct the core before publishing native worker borrows. */
int erts_knytos_progress_ready(void);
/* Startup-only diagnostic; UINT_MAX for an unsupported caller. */
unsigned erts_knytos_queue_phase(void);

struct erts_knytos_progress_snapshot {
    unsigned phase, queue_phase;
    unsigned managed_slots, unmanaged_slots;
    unsigned managed_registered, unmanaged_registered;
    unsigned unused_callbacks, empty_wakeup_slots;
    uint64_t requested_bytes, current;
    int64_t unmanaged_refs[2];
};
/* Startup-only observation. Reference counts are atomic samples, not a
 * quiescence certificate. Hold actual worker gates or exact joins for a stable
 * experiment; no snapshot authorizes reclamation or substitutes for progress. */
int erts_knytos_progress_snapshot(struct erts_knytos_progress_snapshot *);

#endif
