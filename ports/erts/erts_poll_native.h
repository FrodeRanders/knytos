/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_POLL_NATIVE_H
#define KNYTOS_ERTS_POLL_NATIVE_H
#include "knytos.h"
#include "erl_poll.h"

/* Startup owns the sole pollset. Tokens identify real buffer-free timer
 * sources; they are not capabilities or Unix descriptors. Interest deletion
 * never cancels a source. Retain the complete pollset through peer interrupt
 * borrows and exact joins. Finite ERTS deadlines require the initialized common
 * time core and retain one absolute deadline across wakes. Managed pollers
 * still require real thread-progress/scheduler integration. */
int erts_knytos_poll_timer(ErtsPollSet *, uint64_t, ErtsSysFdType *);
int erts_knytos_poll_result(ErtsPollSet *, ErtsSysFdType, struct knytos_poll_result *);
/* Source close requires DEL first. Pending local timers cancel through their
 * actual Rust owner; cached terminal values need no kernel cleanup. */
int erts_knytos_poll_source_close(ErtsPollSet *, ErtsSysFdType);
/* Exclusive terminal stop after exact peer joins; outer storage is retained
 * for runtime lifetime because common poll-thread records still borrow it. */
int erts_knytos_poll_close(ErtsPollSet *);
void erts_knytos_init_check_io(void);
int erts_knytos_check_io_ready(void);
ErtsPollSet *erts_knytos_check_io_pollset(void);
struct erts_knytos_io_snapshot {
    unsigned phase, prepared_driver_locks, registry_objects, registry_slots;
    int pollsets, poll_threads;
};
/* Startup-only diagnostic witness, not completion or retirement authority. */
int erts_knytos_check_io_snapshot(struct erts_knytos_io_snapshot *);
#endif
