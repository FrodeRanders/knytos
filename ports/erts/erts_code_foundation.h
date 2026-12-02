/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_CODE_FOUNDATION_H
#define KNYTOS_ERTS_CODE_FOUNDATION_H
#include <stdint.h>
struct index_table;
void erts_knytos_init_code_foundation(void);
int erts_knytos_code_foundation_ready(void);
unsigned erts_knytos_code_foundation_phase(void);
struct erts_knytos_code_snapshot {
    unsigned phase, debugger_phase, debugger_inactive;
    unsigned code_index_phase, permission_locks, empty_permissions;
    unsigned active_index, staging_index, outstanding_barriers;
    unsigned fun_phase, fun_lock, fun_hashes, fun_tables, empty_fun_tables;
    unsigned callback_sets, empty_hashes, bucket_slots, unloaded_fun_sentinel, interpreter_unstarted;
    uint64_t fun_entry_bytes;
};
/* Startup-only under caller gates/joins. Partial index snapshots read only
 * completed hash/directory prefixes; an empty table is not absence of backing.
 * These observations confer no publication, cleanup or code-barrier authority. */
int erts_knytos_code_foundation_snapshot(struct erts_knytos_code_snapshot *);
void erts_knytos_debugger_snapshot(struct erts_knytos_code_snapshot *);
void erts_knytos_code_permissions_snapshot(struct erts_knytos_code_snapshot *);
void erts_knytos_fun_tables_snapshot(struct erts_knytos_code_snapshot *);
void erts_knytos_fun_index_event(struct index_table *, unsigned);
#endif
