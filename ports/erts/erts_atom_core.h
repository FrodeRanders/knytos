/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_ATOM_CORE_H
#define KNYTOS_ERTS_ATOM_CORE_H
#include <stdint.h>
struct index_table;
struct erts_knytos_atom_snapshot {
    unsigned phase, lock, hash, directory, records, literals, predefined;
    unsigned hash_objects, hash_slots, callbacks, entries, segments, limit;
    uint64_t text_bytes;
};
int erts_knytos_atom_core_ready(void);
unsigned erts_knytos_atom_core_phase(void);
/* Startup-only, under caller gates/joins, without acquiring atom/literal locks.
 * Read only accepted hash/directory prefixes; failed insertion can leave a
 * hash-owned atom whose index segment has not been published. */
int erts_knytos_atom_core_snapshot(struct erts_knytos_atom_snapshot *);
void erts_knytos_atom_index_event(struct index_table *, unsigned);
/* Immutable generated-name borrow after readiness, valid through exact join. */
const char *erts_knytos_predefined_atom_name(unsigned);
#endif
