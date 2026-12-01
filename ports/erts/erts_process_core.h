/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_PROCESS_CORE_H
#define KNYTOS_ERTS_PROCESS_CORE_H
#include <stdint.h>

/* Shared native erl_init continuation after the VM foundation. Constructs
 * filename policy and an empty nonlegacy process index, not live processes or
 * schedulers. Runtime owns the complete accepted prefix through abort. */
void erts_knytos_init_process_core(int ncpu, int size, int legacy);
int erts_knytos_process_core_ready(void);
unsigned erts_knytos_process_core_phase(void);
unsigned erts_knytos_misc_phase(void);
unsigned erts_knytos_process_phase(void);
struct erts_knytos_process_snapshot {
    unsigned phase, misc, process, pix, pix_locks, exit_handler, exit_callbacks;
    unsigned proclist_pool, proclist_threads, proclist_free_blocks;
    unsigned table, table_lock, table_owner, table_capacity, table_count;
    int filename_encoding, user_filename_encoding, filename_warning, printable_characters;
    uint64_t proclist_bytes, table_bytes, last_reductions, last_exact_reductions;
};
/* Startup-only diagnostics. Sample under caller-owned gates or exact joins;
 * empty slots and snapshots grant no process, progress or cleanup authority. */
int erts_knytos_process_core_snapshot(struct erts_knytos_process_snapshot *);
void erts_knytos_process_lock_snapshot(struct erts_knytos_process_snapshot *);
void erts_knytos_process_snapshot(struct erts_knytos_process_snapshot *);
void erts_knytos_process_table_snapshot(struct erts_knytos_process_snapshot *);
#endif
