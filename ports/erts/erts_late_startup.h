/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_LATE_STARTUP_H
#define KNYTOS_ERTS_LATE_STARTUP_H

#include <stdint.h>

/* Startup only, once, after the allocator/errno, I/O and progress helpers.
 * Uses the actual common topology fallback and allocator callbacks. No CPU
 * discovery, scheduler binding or managed participant is supplied. */
void erts_knytos_late_startup(void);
int erts_knytos_late_startup_ready(void);
/* Startup-only phase witness used by the common constructor guards. */
unsigned erts_knytos_late_startup_phase(void);

struct erts_knytos_late_snapshot {
    unsigned phase, topology_phase, counter_phase, msacc_phase;
    unsigned msacc_lock_prepared, msacc_key_published;
    int max_reader_groups, max_counter_groups;
    int main_threads, reader_groups, counter_groups, counter_slots;
    int cpu_configured, cpu_online, cpu_available, cpu_quota;
    int topology_entries, msacc_enabled;
};
/* Startup-only witnesses. Sample only under the caller's own quiescence/gates;
 * these fields convey no authority to release the runtime-lifetime graph. */
int erts_knytos_late_snapshot(struct erts_knytos_late_snapshot *);
void erts_knytos_topology_snapshot(struct erts_knytos_late_snapshot *);
void erts_knytos_msacc_snapshot(struct erts_knytos_late_snapshot *);
unsigned erts_knytos_topology_phase(void);
int erts_knytos_counter_slots(void);

#endif
