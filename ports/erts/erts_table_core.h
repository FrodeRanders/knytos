/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_TABLE_CORE_H
#define KNYTOS_ERTS_TABLE_CORE_H
#include <stdint.h>
struct index_table;
struct erts_knytos_index_prefix {
    unsigned started, hashes, directories, empty_hashes, empty_tables, callbacks;
    uint64_t bucket_slots;
};
struct erts_knytos_table_snapshot {
    unsigned phase, export_phase, record_phase, module_phase;
    unsigned export_lock, record_lock, module_locks, register_phase, register_lock;
    unsigned register_hash, register_empty, register_callbacks, message_phase;
    unsigned message_chunks, message_blocks, message_idle;
    uint64_t export_bytes, module_bytes, register_slots, message_bytes;
    struct erts_knytos_index_prefix exports, records, modules;
};
void erts_knytos_init_table_core(void);
int erts_knytos_table_core_ready(void);
unsigned erts_knytos_table_core_phase(void);
/* Startup-only, under constructor gates or exact joins; never acquires locks. */
int erts_knytos_table_core_snapshot(struct erts_knytos_table_snapshot *);
void erts_knytos_export_snapshot(struct erts_knytos_table_snapshot *);
void erts_knytos_record_snapshot(struct erts_knytos_table_snapshot *);
void erts_knytos_module_snapshot(struct erts_knytos_table_snapshot *);
void erts_knytos_register_snapshot(struct erts_knytos_table_snapshot *);
void erts_knytos_message_snapshot(struct erts_knytos_table_snapshot *);
void erts_knytos_table_index_begin(unsigned);
void erts_knytos_table_index_end(unsigned);
void erts_knytos_table_index_prefix(unsigned, struct erts_knytos_index_prefix *);
#endif
