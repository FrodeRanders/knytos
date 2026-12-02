/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_SCHEDULER_LAYOUT_H
#define KNYTOS_ERTS_SCHEDULER_LAYOUT_H
#include <stdint.h>

/* Runs the actual scheduler constructor with one normal, dirty CPU and dirty
 * I/O scheduler, one poller and no dirty allocator instances. Constructs the
 * complete layout without starting threads, installing scheduler TSD or
 * registering managed participants. All accepted backing remains runtime-owned. */
void erts_knytos_init_scheduler_layout(void);
int erts_knytos_scheduler_layout_ready(void);
unsigned erts_knytos_scheduler_layout_phase(void);
struct erts_knytos_scheduler_snapshot {
    unsigned phase, local_pools, runq_owner, runq_locks, dirty_sleep_locks, runq_initialized;
    unsigned sleep_blocks, sleep_initialized, data_blocks, registers;
    unsigned normal_records, dirty_records, shadow_blocks;
    unsigned aux_queue_owner, aux_queues, empty_aux_queues, callback_matches;
    unsigned balance_lock, migration_owner, migration_published, migration_free, suspend_lock;
    unsigned port_phase, port_pools, port_threads;
    unsigned normal_schedulers, dirty_cpu_schedulers, dirty_io_schedulers, aux_threads;
    int halt_progress, halt_code;
    uint64_t pool_bytes;
};
/* Startup-only observation under caller-owned gates/joins. Idle queues and
 * constructed records convey no scheduler identity, grace period or release
 * authority. The port helper observes only completed pool constructors. */
int erts_knytos_scheduler_snapshot(struct erts_knytos_scheduler_snapshot *);
void erts_knytos_port_task_snapshot(struct erts_knytos_scheduler_snapshot *);
#endif
