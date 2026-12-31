/* Freestanding restricted-worker callbacks. No syscalls, physical mappings,
 * privileged instructions, host allocator or external asynchronous work.
 * Static RAM belongs to the whole private image, never to a scalar resource ID.
 * This is not a kernel adapter or a sandbox for C memory corruption. */
#include "adapter.h"
#include <uacpi/acpi.h>
#include <uacpi/kernel_api.h>
#include <uacpi/internal/opcodes.h>

#if !defined(UACPI_REDUCED_HARDWARE) || !defined(UACPI_NATIVE_MMIO) || \
    !defined(UACPI_USE_BUILTIN_STRING) || defined(UACPI_BAREBONES_MODE) || \
    defined(UACPI_SIZED_FREES) || defined(UACPI_FORMATTED_LOGGING)
#error Unsupported restricted-worker configuration
#endif

#define ALIGNMENT _Alignof(max_align_t)
#define MAX_VIEWS 1024u
#define MAX_INPUT_BYTES (1024u * 1024u + 3u * 65536u)
enum phase { UNUSED, TABLES, SEALED, COMPLETE };
enum kind { MEMORY, SEMAPHORE, SPINLOCK };
struct allocation {
    size_t offset, length;
    uint32_t units;
    enum kind kind;
};
struct view { void *address; size_t length, refs; };
static struct {
    enum phase phase;
    struct knytos_aml_stats stats;
    struct knytos_aml_span spans[KNYTOS_AML_SPANS];
    size_t span_count;
    uint64_t rsdp, deadline, last_ns, dispatch_limit;
    bool (*clock_ns)(void *, uint64_t *);
    void *clock_context;
    bool in_clock;
    unsigned irq_depth;
    size_t heap_limit, live_limit, allocation_limit;
    struct allocation allocations[KNYTOS_AML_LIVE_ALLOCATIONS];
    struct view views[MAX_VIEWS];
    _Alignas(max_align_t) unsigned char heap[KNYTOS_AML_HEAP_BYTES];
} owner;

static void fail(enum knytos_aml_failure reason)
{
    if (owner.stats.failure == KNYTOS_AML_OK) owner.stats.failure = reason;
}
static uacpi_status deny(enum knytos_aml_failure reason)
{
    if (owner.stats.denied != UINT32_MAX) owner.stats.denied++;
    fail(reason);
    return UACPI_STATUS_DENIED;
}
static bool active(void)
{
    if (owner.phase != TABLES && owner.phase != SEALED) fail(KNYTOS_AML_LIFECYCLE);
    return owner.stats.failure == KNYTOS_AML_OK;
}
static bool read_clock(uint64_t *value)
{
    if (owner.in_clock) { fail(KNYTOS_AML_CLOCK); return false; }
    owner.in_clock = true;
    bool ok = owner.clock_ns(owner.clock_context, value);
    owner.in_clock = false;
    if (!ok || *value < owner.last_ns) fail(KNYTOS_AML_CLOCK);
    if (owner.stats.failure != KNYTOS_AML_OK) return false;
    owner.last_ns = *value;
    return true;
}
static bool within_budget(void)
{
    uint64_t now = 0;
    if (!active() || !read_clock(&now)) return false;
    if (now >= owner.deadline) fail(KNYTOS_AML_DEADLINE);
    return owner.stats.failure == KNYTOS_AML_OK;
}
static bool overlap(uint64_t a, size_t alen, uint64_t b, size_t blen)
{
    return a < b + blen && b < a + alen;
}
bool knytos_aml_adapter_begin(const struct knytos_aml_config *c)
{
    if (owner.phase != UNUSED || owner.stats.failure != KNYTOS_AML_OK) {
        fail(KNYTOS_AML_LIFECYCLE); return false;
    }
    /* A rejected begin is terminal too; never reinitialize engine-owned state. */
    owner.phase = TABLES;
    if (!c || !c->spans || !c->span_count || c->span_count > KNYTOS_AML_SPANS ||
        !c->clock_ns || !c->budget_ns || c->budget_ns > KNYTOS_AML_BUDGET_NS ||
        !c->dispatch_limit || c->dispatch_limit > KNYTOS_AML_DISPATCHES ||
        !c->heap_limit || c->heap_limit > KNYTOS_AML_HEAP_BYTES ||
        !c->live_limit || c->live_limit > KNYTOS_AML_LIVE_ALLOCATIONS ||
        !c->allocation_limit || c->allocation_limit > KNYTOS_AML_TOTAL_ALLOCATIONS) {
        fail(KNYTOS_AML_CONFIG); return false;
    }
    size_t bytes = 0;
    bool rsdp_found = false;
    for (size_t i = 0; i < c->span_count; i++) {
        const struct knytos_aml_span *s = &c->spans[i];
        uintptr_t virtual = (uintptr_t)s->bytes;
        if (!s->address || !virtual || !s->length || s->length > 65536u ||
            s->address > UINT64_MAX - s->length || virtual > UINTPTR_MAX - s->length ||
            s->length > MAX_INPUT_BYTES - bytes ||
            overlap(virtual, s->length, (uintptr_t)&owner, sizeof(owner))) {
            fail(KNYTOS_AML_CONFIG); return false;
        }
        for (size_t j = 0; j < i; j++) {
            const struct knytos_aml_span *p = &owner.spans[j];
            if (overlap(s->address, s->length, p->address, p->length) ||
                overlap(virtual, s->length, (uintptr_t)p->bytes, p->length)) {
                fail(KNYTOS_AML_CONFIG); return false;
            }
        }
        owner.spans[i].address = s->address;
        owner.spans[i].bytes = s->bytes;
        owner.spans[i].length = s->length;
        bytes += s->length;
        if (c->rsdp_address >= s->address && s->length >= sizeof(struct acpi_rsdp) &&
            c->rsdp_address - s->address <= s->length - sizeof(struct acpi_rsdp)) rsdp_found = true;
    }
    if (!rsdp_found) { fail(KNYTOS_AML_CONFIG); return false; }
    owner.span_count = c->span_count;
    owner.rsdp = c->rsdp_address;
    owner.clock_ns = c->clock_ns;
    owner.clock_context = c->clock_context;
    owner.dispatch_limit = c->dispatch_limit;
    owner.heap_limit = c->heap_limit;
    owner.live_limit = c->live_limit;
    owner.allocation_limit = c->allocation_limit;
    uint64_t now = 0;
    if (!read_clock(&now)) return false;
    if (now > UINT64_MAX - c->budget_ns) { fail(KNYTOS_AML_CLOCK); return false; }
    owner.deadline = now + c->budget_ns;
    return true;
}
bool knytos_aml_adapter_seal_inputs(void)
{
    if (owner.phase != TABLES) { fail(KNYTOS_AML_LIFECYCLE); return false; }
    if (!within_budget()) return false;
    owner.phase = SEALED;
    return true;
}
bool knytos_aml_adapter_finish(void)
{
    if (owner.phase != SEALED) { fail(KNYTOS_AML_LIFECYCLE); return false; }
    if (!within_budget()) return false;
    if (owner.stats.live_allocations || owner.stats.views || owner.irq_depth) {
        fail(KNYTOS_AML_INCOMPLETE); return false;
    }
    owner.phase = COMPLETE;
    return true;
}
void knytos_aml_adapter_stats(struct knytos_aml_stats *output) { *output = owner.stats; }

uacpi_status knytos_aml_checkpoint(void)
{
    if (!within_budget()) return UACPI_STATUS_DENIED;
    if (owner.stats.dispatches == owner.dispatch_limit) return deny(KNYTOS_AML_DISPATCH);
    owner.stats.dispatches++;
    return UACPI_STATUS_OK;
}
uacpi_status knytos_aml_opcode(unsigned int opcode)
{
    if (!active()) return UACPI_STATUS_DENIED;
    switch (opcode) {
    case UACPI_AML_OP_LoadOp: case UACPI_AML_OP_LoadTableOp: case UACPI_AML_OP_UnloadOp:
    case UACPI_AML_OP_DataRegionOp: case UACPI_AML_OP_NotifyOp:
        return deny(KNYTOS_AML_OPCODE);
    default: return UACPI_STATUS_OK;
    }
}
void knytos_aml_fault(uacpi_status status) { (void)status; fail(KNYTOS_AML_ENGINE); }

static void *allocate(size_t size, enum kind kind, uint32_t units)
{
    if (!within_budget()) return NULL;
    if (owner.stats.live_allocations == owner.live_limit ||
        owner.stats.allocations == owner.allocation_limit) {
        fail(KNYTOS_AML_ALLOCATION_LIMIT); return NULL;
    }
    if (!size) size = 1;
    if (size > SIZE_MAX - (ALIGNMENT - 1)) { fail(KNYTOS_AML_HEAP); return NULL; }
    size = (size + ALIGNMENT - 1) / ALIGNMENT * ALIGNMENT;
    size_t offset = 0, index = 0, count = owner.stats.live_allocations;
    for (; index < count; index++) {
        if (size <= owner.allocations[index].offset - offset) break;
        offset = owner.allocations[index].offset + owner.allocations[index].length;
    }
    if (offset > owner.heap_limit || size > owner.heap_limit - offset) {
        fail(KNYTOS_AML_HEAP); return NULL;
    }
    /* Fixed metadata and the entire arena are image-owned, not per-request
     * allocator overhead. No fallible work follows publication. */
    for (size_t i = count; i > index; i--) owner.allocations[i] = owner.allocations[i - 1];
    owner.allocations[index].offset = offset;
    owner.allocations[index].length = size;
    owner.allocations[index].kind = kind;
    owner.allocations[index].units = units;
    owner.stats.allocations++;
    owner.stats.live_allocations++;
    owner.stats.live_bytes += size;
    if (owner.stats.live_bytes > owner.stats.peak_bytes) owner.stats.peak_bytes = owner.stats.live_bytes;
    if (owner.stats.live_allocations > owner.stats.peak_allocations) owner.stats.peak_allocations = owner.stats.live_allocations;
    return owner.heap + offset;
}
static struct allocation *find(void *memory, enum kind kind)
{
    for (size_t i = 0; i < owner.stats.live_allocations; i++) {
        struct allocation *a = &owner.allocations[i];
        if (memory == owner.heap + a->offset && a->kind == kind) return a;
    }
    fail(KNYTOS_AML_FREE);
    return NULL;
}
static void release(void *memory, enum kind kind)
{
    if (!memory || !active()) return;
    struct allocation *a = find(memory, kind);
    if (!a) return;
    if (kind == SPINLOCK && !a->units) { fail(KNYTOS_AML_SYNC); return; }
    size_t index = (size_t)(a - owner.allocations);
    for (size_t i = 0; i < a->length; i++) owner.heap[a->offset + i] = 0;
    owner.stats.live_bytes -= a->length;
    owner.stats.live_allocations--;
    for (size_t i = index; i < owner.stats.live_allocations; i++) owner.allocations[i] = owner.allocations[i + 1];
}
void *uacpi_kernel_alloc(uacpi_size size) { return allocate(size, MEMORY, 0); }
void uacpi_kernel_free(void *memory) { release(memory, MEMORY); }

uacpi_status uacpi_kernel_get_rsdp(uacpi_phys_addr *address)
{
    if (owner.phase != TABLES || !within_budget()) return deny(KNYTOS_AML_INPUT);
    *address = owner.rsdp;
    return UACPI_STATUS_OK;
}
void *uacpi_kernel_map(uacpi_phys_addr address, uacpi_size length)
{
    if (owner.phase != TABLES || !within_budget() || !length) {
        deny(KNYTOS_AML_INPUT); return UACPI_MAP_FAILED;
    }
    for (size_t i = 0; i < owner.span_count; i++) {
        const struct knytos_aml_span *s = &owner.spans[i];
        if (address < s->address || length > s->length || address - s->address > s->length - length) continue;
        void *bytes = (unsigned char *)s->bytes + (size_t)(address - s->address);
        size_t empty = MAX_VIEWS;
        for (size_t j = 0; j < MAX_VIEWS; j++) {
            struct view *v = &owner.views[j];
            if (!v->refs) { empty = j; continue; }
            if (v->address == bytes && v->length == length) {
                if (owner.stats.views == MAX_VIEWS) break;
                v->refs++; owner.stats.views++; return bytes;
            }
        }
        if (empty < MAX_VIEWS && owner.stats.views < MAX_VIEWS) {
            owner.views[empty].address = bytes;
            owner.views[empty].length = length;
            owner.views[empty].refs = 1;
            owner.stats.views++; return bytes;
        }
        deny(KNYTOS_AML_VIEW); return UACPI_MAP_FAILED;
    }
    deny(KNYTOS_AML_INPUT); return UACPI_MAP_FAILED;
}
void uacpi_kernel_unmap(void *address, uacpi_size length)
{
    if (!active()) return;
    for (size_t i = 0; i < MAX_VIEWS; i++) {
        struct view *v = &owner.views[i];
        if (v->refs && v->address == address && v->length == length) {
            v->refs--; owner.stats.views--; return;
        }
    }
    fail(KNYTOS_AML_VIEW);
}
void uacpi_kernel_log(uacpi_log_level level, const uacpi_char *message) { (void)level; (void)message; }
uacpi_u64 uacpi_kernel_get_nanoseconds_since_boot(void)
{
    uint64_t now = owner.last_ns;
    if (active() && read_clock(&now) && now >= owner.deadline) fail(KNYTOS_AML_DEADLINE);
    return now;
}

/* Logical serialization only, valid solely in the private one-thread profile.
 * No CPU interrupt state is read or changed. A would-block path is terminal. */
uacpi_handle uacpi_kernel_create_semaphore(uacpi_u32 units) { return allocate(1, SEMAPHORE, units); }
void uacpi_kernel_free_semaphore(uacpi_handle handle) { release(handle, SEMAPHORE); }
uacpi_status uacpi_kernel_wait_for_semaphore(uacpi_handle handle, uacpi_u16 timeout)
{
    (void)timeout;
    if (!within_budget()) return UACPI_STATUS_DENIED;
    struct allocation *a = find(handle, SEMAPHORE);
    if (!a) return UACPI_STATUS_DENIED;
    if (!a->units) return deny(KNYTOS_AML_WAIT);
    a->units--; return UACPI_STATUS_OK;
}
void uacpi_kernel_signal_semaphore(uacpi_handle handle)
{
    if (!active()) return;
    struct allocation *a = find(handle, SEMAPHORE);
    if (!a) return;
    if (a->units == UINT32_MAX) { fail(KNYTOS_AML_SYNC); return; }
    a->units++;
}
uacpi_thread_id uacpi_kernel_get_thread_id(void) { return &owner; }
uacpi_interrupt_state uacpi_kernel_disable_interrupts(void)
{
    if (!active()) return 0;
    if (owner.irq_depth == 32) { fail(KNYTOS_AML_SYNC); return 0; }
    return owner.irq_depth++;
}
void uacpi_kernel_restore_interrupts(uacpi_interrupt_state state)
{
    if (!active()) return;
    if (!owner.irq_depth || state != owner.irq_depth - 1) { fail(KNYTOS_AML_SYNC); return; }
    owner.irq_depth--;
}
uacpi_handle uacpi_kernel_create_spinlock(void) { return allocate(1, SPINLOCK, 1); }
void uacpi_kernel_free_spinlock(uacpi_handle handle) { release(handle, SPINLOCK); }
uacpi_cpu_flags uacpi_kernel_lock_spinlock(uacpi_handle handle)
{
    if (!within_budget()) return 0;
    struct allocation *a = find(handle, SPINLOCK);
    if (!a) return 0;
    if (!a->units) { fail(KNYTOS_AML_SYNC); return 0; }
    a->units = 0;
    return uacpi_kernel_disable_interrupts();
}
void uacpi_kernel_unlock_spinlock(uacpi_handle handle, uacpi_cpu_flags flags)
{
    if (!active()) return;
    struct allocation *a = find(handle, SPINLOCK);
    if (!a) return;
    if (a->units) { fail(KNYTOS_AML_SYNC); return; }
    uacpi_kernel_restore_interrupts(flags);
    if (owner.stats.failure == KNYTOS_AML_OK) a->units = 1;
}

void uacpi_kernel_stall(uacpi_u8 usec) { (void)usec; deny(KNYTOS_AML_WAIT); }
void uacpi_kernel_sleep(uacpi_u64 msec) { (void)msec; deny(KNYTOS_AML_WAIT); }
uacpi_handle uacpi_kernel_create_work_item(void) { deny(KNYTOS_AML_ASYNC); return NULL; }
void uacpi_kernel_free_work_item(uacpi_handle item) { (void)item; deny(KNYTOS_AML_ASYNC); }
void uacpi_kernel_schedule_work(uacpi_work_type type, uacpi_handle item, uacpi_work_handler handler, uacpi_handle context)
{ (void)type; (void)item; (void)handler; (void)context; deny(KNYTOS_AML_ASYNC); }
/* No work can have been accepted. Reset may check this invariant. */
uacpi_status uacpi_kernel_wait_for_work_completion(void) { return active() ? UACPI_STATUS_OK : UACPI_STATUS_DENIED; }
uacpi_status uacpi_kernel_handle_firmware_request(uacpi_firmware_request *request)
{ (void)request; return deny(KNYTOS_AML_FIRMWARE); }
uacpi_status uacpi_kernel_install_interrupt_handler(uacpi_u32 irq, uacpi_interrupt_handler handler, uacpi_handle context, uacpi_handle *output)
{ (void)irq; (void)handler; (void)context; (void)output; return deny(KNYTOS_AML_HARDWARE); }
uacpi_status uacpi_kernel_uninstall_interrupt_handler(uacpi_interrupt_handler handler, uacpi_handle handle)
{ (void)handler; (void)handle; return deny(KNYTOS_AML_HARDWARE); }
uacpi_status uacpi_kernel_pci_device_open(uacpi_pci_address address, uacpi_handle *output)
{ (void)address; (void)output; return deny(KNYTOS_AML_HARDWARE); }
void uacpi_kernel_pci_device_close(uacpi_handle device) { (void)device; deny(KNYTOS_AML_HARDWARE); }
uacpi_status uacpi_kernel_io_map(uacpi_io_addr address, uacpi_size length, uacpi_handle *output)
{ (void)address; (void)length; (void)output; return deny(KNYTOS_AML_HARDWARE); }
void uacpi_kernel_io_unmap(uacpi_handle handle) { (void)handle; deny(KNYTOS_AML_HARDWARE); }
#define IO_ACCESS(width) \
uacpi_status uacpi_kernel_io_read##width(uacpi_handle h, uacpi_size o, uacpi_u##width *v) \
{ (void)h; (void)o; (void)v; return deny(KNYTOS_AML_HARDWARE); } \
uacpi_status uacpi_kernel_io_write##width(uacpi_handle h, uacpi_size o, uacpi_u##width v) \
{ (void)h; (void)o; (void)v; return deny(KNYTOS_AML_HARDWARE); } \
uacpi_status uacpi_kernel_pci_read##width(uacpi_handle h, uacpi_size o, uacpi_u##width *v) \
{ (void)h; (void)o; (void)v; return deny(KNYTOS_AML_HARDWARE); } \
uacpi_status uacpi_kernel_pci_write##width(uacpi_handle h, uacpi_size o, uacpi_u##width v) \
{ (void)h; (void)o; (void)v; return deny(KNYTOS_AML_HARDWARE); }
IO_ACCESS(8)
IO_ACCESS(16)
IO_ACCESS(32)
#define MMIO_ACCESS(width) \
uacpi_u##width uacpi_kernel_mmio_read##width(void *p) \
{ (void)p; deny(KNYTOS_AML_HARDWARE); return 0; } \
void uacpi_kernel_mmio_write##width(void *p, uacpi_u##width v) \
{ (void)p; (void)v; deny(KNYTOS_AML_HARDWARE); }
MMIO_ACCESS(8)
MMIO_ACCESS(16)
MMIO_ACCESS(32)
MMIO_ACCESS(64)
