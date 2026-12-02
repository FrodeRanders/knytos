/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_CODE_STORAGE_H
#define KNYTOS_ERTS_CODE_STORAGE_H
#include <stdint.h>
int erts_knytos_code_storage_ready(void);
unsigned erts_knytos_code_storage_phase(void);
struct erts_knytos_code_storage_snapshot {
    unsigned phase, catches_phase, initialized_pools, shared_vectors, catch_slots;
    unsigned ranges_phase, initialized_ranges, empty_ranges, literal_capacity, literal_vector;
    uint64_t range_bytes, total_code_bytes;
};
/* Startup-only scalar observations of completed prefixes. Empty tables retain
 * their actual backing. No publication, disposal or retirement authority. */
int erts_knytos_code_storage_snapshot(struct erts_knytos_code_storage_snapshot *);
void erts_knytos_catches_snapshot(struct erts_knytos_code_storage_snapshot *);
void erts_knytos_ranges_snapshot(struct erts_knytos_code_storage_snapshot *);
#endif
