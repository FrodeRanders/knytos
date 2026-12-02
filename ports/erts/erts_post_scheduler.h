/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_POST_SCHEDULER_H
#define KNYTOS_ERTS_POST_SCHEDULER_H
#include <stdint.h>
void erts_knytos_init_post_scheduler(void);
int erts_knytos_post_scheduler_ready(void);
unsigned erts_knytos_post_scheduler_phase(void);
unsigned erts_knytos_topology_core_phase(void);
unsigned erts_knytos_gc_core_phase(void);
struct erts_knytos_post_snapshot {
    unsigned phase, topology_phase, topology_lock, topology_map;
    unsigned callback_blocks, group_blocks, bind_none, unbound_scheduler;
    unsigned reader_map_absent, counter_map_published, counter_map_empty;
    unsigned counter_callback, callback_attempts;
    unsigned gc_phase, heap_sizes, normal_gc_zero, dirty_gc_lock, dirty_gc_zero, gc_pool;
    uint64_t heap_min, binary_vheap_min, first_heap, last_heap, gc_pool_bytes;
};
/* Startup-only, under caller gates/joins. Failed constructors may retain a
 * held topology lock and private callback backing. Observation takes no locks
 * and grants no cleanup authority. No callback or collection is performed. */
int erts_knytos_post_scheduler_snapshot(struct erts_knytos_post_snapshot *);
void erts_knytos_topology_core_snapshot(struct erts_knytos_post_snapshot *);
void erts_knytos_gc_core_snapshot(struct erts_knytos_post_snapshot *);
/* Immutable table observation after GC initialization; workers borrow it only
 * through exact join. Rejection leaves the destination unchanged. */
int erts_knytos_heap_size(unsigned index, uint64_t *value);
#endif
