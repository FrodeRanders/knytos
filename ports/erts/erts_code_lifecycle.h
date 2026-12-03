/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_CODE_LIFECYCLE_H
#define KNYTOS_ERTS_CODE_LIFECYCLE_H
#include <stdint.h>
void erts_knytos_init_code_lifecycle(unsigned limit);
int erts_knytos_code_lifecycle_ready(void);
unsigned erts_knytos_code_lifecycle_phase(void);
struct erts_knytos_code_lifecycle_snapshot {
    unsigned phase,constructor_phase,literal_phase,purge_phase;
    unsigned literal_lock,purge_lock,counter_array,counters_initialized,counter_defaults;
    unsigned empty_release_queue,no_copy_area,no_block_area,no_collector,no_purger;
    unsigned block_index,wait_scheduler,block_state,wait_export,purge_export;
    unsigned empty_purge,default_vectors,process_capacity,fun_capacity;
    uint64_t counter_bytes,request_limit;
};
/* Startup-only scalar observations of completed prefixes. They confer no
 * publication, replay, literal retirement or physical cleanup authority. */
int erts_knytos_code_lifecycle_snapshot(struct erts_knytos_code_lifecycle_snapshot *);
/* One bounded native continuation of the existing startup export owner.
 * Only its two prescribed metadata MFAs may be published, once, in order. */
void erts_knytos_code_exports_begin(void);
void erts_knytos_code_exports_end(void);
#endif
