/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_TIME_CORE_H
#define KNYTOS_ERTS_TIME_CORE_H
#include <stdint.h>

/* The real common time constructor, once on startup after native early_init.
 * The reviewed profile is correction enabled and multi-time-warp. It prepares
 * initial correction data, not a scheduler, correction/refresh producer or
 * time-offset monitor delivery. Accepted backing has runtime lifetime. */
void erts_knytos_init_time_core(void);
int erts_knytos_time_core_ready(void);
unsigned erts_knytos_time_core_phase(void);
unsigned erts_knytos_time_supervisor_phase(void);
unsigned erts_knytos_hl_timer_phase(void);

struct erts_knytos_time_snapshot {
    unsigned core_phase, system_phase, supervisor_phase, timer_phase;
    int correction, warp_mode;
    int64_t monotonic_unit, clock_tick_resolution;
    int64_t initial_monotonic, initial_system, monotonic_offset, time_offset;
    uint64_t monotonic_resolution, system_resolution;
    unsigned monitors;
};
/* Startup-only, immutable preparation witnesses after readiness. Neither this
 * snapshot nor a deadline observation authorizes release or scheduler progress. */
int erts_knytos_time_snapshot(struct erts_knytos_time_snapshot *);
#endif
