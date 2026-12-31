#ifndef KNYTOS_AML_ADAPTER_H
#define KNYTOS_AML_ADAPTER_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Private single-threaded worker ABI, not a wire format or a capability API.
 * Caller retains immutable input backing until the worker is retired. The clock
 * must be nonblocking/nonreentrant and needs no service, key or device grant.
 * No native launcher currently establishes those obligations. */
#define KNYTOS_AML_HEAP_BYTES (4u * 1024u * 1024u)
#define KNYTOS_AML_LIVE_ALLOCATIONS 4096u
#define KNYTOS_AML_TOTAL_ALLOCATIONS 100000u
#define KNYTOS_AML_DISPATCHES 100000u
#define KNYTOS_AML_BUDGET_NS 250000000ull
#define KNYTOS_AML_SPANS 259u

enum knytos_aml_failure {
    KNYTOS_AML_OK, KNYTOS_AML_LIFECYCLE, KNYTOS_AML_CONFIG,
    KNYTOS_AML_CLOCK, KNYTOS_AML_DEADLINE, KNYTOS_AML_DISPATCH,
    KNYTOS_AML_HEAP, KNYTOS_AML_ALLOCATION_LIMIT, KNYTOS_AML_FREE,
    KNYTOS_AML_INPUT, KNYTOS_AML_VIEW, KNYTOS_AML_SYNC,
    KNYTOS_AML_WAIT, KNYTOS_AML_HARDWARE, KNYTOS_AML_ASYNC,
    KNYTOS_AML_FIRMWARE, KNYTOS_AML_OPCODE, KNYTOS_AML_ENGINE,
    KNYTOS_AML_INCOMPLETE
};

struct knytos_aml_span {
    uint64_t address;
    const void *bytes;
    size_t length;
};

struct knytos_aml_config {
    const struct knytos_aml_span *spans;
    size_t span_count;
    uint64_t rsdp_address;
    bool (*clock_ns)(void *context, uint64_t *value);
    void *clock_context;
    uint64_t budget_ns, dispatch_limit;
    size_t heap_limit, live_limit, allocation_limit;
};

struct knytos_aml_stats {
    enum knytos_aml_failure failure;
    uint64_t dispatches;
    size_t live_bytes, peak_bytes, live_allocations, peak_allocations;
    size_t allocations, views;
    unsigned denied;
};

/* Exactly one attempt per private image. Begin copies descriptors, not bytes.
 * Seal after initialize + pinning, before namespace load/evaluation. Successful
 * finish requires engine reset and zero internal allocations/views. It is not a
 * root/stack retirement acknowledgement. Failure retains private state to exit. */
bool knytos_aml_adapter_begin(const struct knytos_aml_config *config);
bool knytos_aml_adapter_seal_inputs(void);
bool knytos_aml_adapter_finish(void);
void knytos_aml_adapter_stats(struct knytos_aml_stats *output);

#endif
