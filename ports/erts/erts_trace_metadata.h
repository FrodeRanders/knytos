/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_TRACE_METADATA_H
#define KNYTOS_ERTS_TRACE_METADATA_H
#include <stdint.h>
/* Partial startup metadata only. Full tracing requires a managed dispatcher,
 * initialized opcodes/trap exports and complete message/trace ownership. */
void erts_knytos_init_trace_metadata(void);
int erts_knytos_trace_metadata_ready(void);
unsigned erts_knytos_trace_metadata_phase(void);
void erts_knytos_init_trace_session_metadata(void);
struct erts_knytos_trace_snapshot {
    unsigned phase, session_phase, bp_phase, tracer_phase;
    unsigned session_defaults, empty_sessions, empty_cleaner, counters_zero;
    unsigned system_defaults, hash_present, hash_buckets, hash_objects, hash_callbacks;
    unsigned dispatcher_unstarted, trap_unstarted, breakpoint_index;
};
/* Startup-only scalar observations of completed prefixes, never cleanup or
 * publication authority. Accepted metadata remains runtime-lifetime storage. */
int erts_knytos_trace_metadata_snapshot(struct erts_knytos_trace_snapshot *);
void erts_knytos_trace_session_snapshot(struct erts_knytos_trace_snapshot *);
void erts_knytos_trace_bp_snapshot(struct erts_knytos_trace_snapshot *);
int erts_knytos_trace_has_module(uintptr_t);
#endif
