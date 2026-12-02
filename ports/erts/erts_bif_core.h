/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_BIF_CORE_H
#define KNYTOS_ERTS_BIF_CORE_H
#include <stdint.h>
struct erts_knytos_bif_snapshot {
    unsigned phase,info_phase,completed_traps,keys,os_phase,os_temp_live,os_version_available,ddll_phase;
    unsigned export_creation,private_exports,initialized_exports,lambda_reservations,lambdas;
    unsigned hash_objects[3],entries[3],segments[3];
    uint64_t export_bytes;
};
void erts_knytos_init_bif_core(void);
int erts_knytos_bif_core_ready(void);
unsigned erts_knytos_bif_core_phase(void);
/* Startup-only, under constructor gates or exact joins; never takes locks. */
int erts_knytos_bif_core_snapshot(struct erts_knytos_bif_snapshot *);
void erts_knytos_bif_info_snapshot(struct erts_knytos_bif_snapshot *);
void erts_knytos_export_objects_snapshot(struct erts_knytos_bif_snapshot *);
void erts_knytos_ddll_snapshot(struct erts_knytos_bif_snapshot *);
void erts_knytos_export_creation_begin(void);
void erts_knytos_export_creation_end(void);
/* Immutable actual static process-info list and trap borrows after readiness;
 * valid through the caller's exact worker join, never an owning term copy. */
uintptr_t erts_knytos_process_info_keys(void);
const void *erts_knytos_bif_trap(unsigned);
#endif
