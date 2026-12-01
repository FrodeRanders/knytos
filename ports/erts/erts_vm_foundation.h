/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_VM_FOUNDATION_H
#define KNYTOS_ERTS_VM_FOUNDATION_H
#include <stdint.h>
#include <stddef.h>
/* Shared native erl_init prefix: actual literals, monitor/link layout, unique
 * counters, signal-queue constants and time construction. Runtime owns every
 * accepted prefix through terminal failure. No process/scheduler is created. */
/* Internal allocation boundary; actual global literal allocator supplies bytes. */
void *erts_knytos_literal_chunk_alloc(size_t);
void erts_knytos_init_vm_foundation(void);
int erts_knytos_vm_foundation_ready(void);
unsigned erts_knytos_vm_foundation_phase(void);
unsigned erts_knytos_literal_phase(void);
unsigned erts_knytos_monitor_phase(void);
unsigned erts_knytos_unique_phase(void);
unsigned erts_knytos_signal_phase(void);
struct erts_knytos_foundation_snapshot {
    unsigned phase, literals, monitors, unique, signals;
    unsigned literal_chunks, reference_owner, hashes, locks, hash_objects;
    uint64_t literal_words_used, literal_words_reserved, reference_seed;
};
/* Startup-only diagnostic, not release authority. Sample counters only under
 * the caller's own worker gates/joins. It conveys no managed grace period. */
int erts_knytos_foundation_snapshot(struct erts_knytos_foundation_snapshot*);
void erts_knytos_literal_snapshot(struct erts_knytos_foundation_snapshot*);
void erts_knytos_unique_snapshot(struct erts_knytos_foundation_snapshot*);
#endif
