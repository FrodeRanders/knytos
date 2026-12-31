/*
 * Host-only uACPI qualification adapter. All engine state, returned objects,
 * input bytes and accounting belong to this single-threaded process. Failure
 * is terminal: no result, reset, method replay or hardware cleanup is attempted
 * by the adapter. Process exit disposes its RAM; there are no external grants.
 * These callbacks are deliberately not a kernel implementation.
 */
#include <assert.h>
#include <errno.h>
#include <inttypes.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/mman.h>
#include <unistd.h>

#include <uacpi/acpi.h>
#include <uacpi/context.h>
#include <uacpi/kernel_api.h>
#include <uacpi/internal/opcodes.h>
#include <uacpi/internal/namespace.h>
#include <uacpi/internal/utilities.h>
#include <uacpi/namespace.h>
#include <uacpi/tables.h>
#include <uacpi/types.h>
#include <uacpi/uacpi.h>

#define INPUT_BYTES (1024u * 1024u)
#define MAX_INPUTS 256u
#define MAX_TABLE_BYTES 65536u
#define MAX_LIVE_ALLOCATIONS 4096u
#define MAX_TOTAL_ALLOCATIONS 100000u
#define RESULT_BYTES 4096u
#define SLOT_ADDRESS(i) (0x10000ull * ((i) + 1))

static struct {
    const char *failure;
    size_t live_bytes, peak_bytes, live_count, peak_count, allocations, heap_limit;
    uint64_t dispatches, dispatch_limit, deadline_ns;
    int frozen_clock, table_maps_open;
    unsigned denied_accesses, log_messages;
} owner;

static uint64_t monotonic_ns(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
        abort();
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}
static void reject(const char *reason)
{
    if (!owner.failure)
        owner.failure = reason;
}
static uacpi_status deny(const char *reason)
{
    owner.denied_accesses++;
    reject(reason);
    return UACPI_STATUS_DENIED;
}
uacpi_status knytos_aml_checkpoint(void)
{
    if (owner.failure)
        return UACPI_STATUS_DENIED;
    if (owner.dispatches == owner.dispatch_limit) {
        reject("dispatch-limit");
        return UACPI_STATUS_DENIED;
    }
    if (monotonic_ns() >= owner.deadline_ns) {
        reject("deadline");
        return UACPI_STATUS_TIMEOUT;
    }
    owner.dispatches++;
    return UACPI_STATUS_OK;
}
uacpi_status knytos_aml_opcode(unsigned int opcode)
{
    switch (opcode) {
    case UACPI_AML_OP_LoadOp:
    case UACPI_AML_OP_LoadTableOp:
    case UACPI_AML_OP_UnloadOp:
        return deny("dynamic-table");
    case UACPI_AML_OP_DataRegionOp:
        return deny("table-region");
    case UACPI_AML_OP_NotifyOp:
        return deny("notify-denied");
    default:
        return UACPI_STATUS_OK;
    }
}
void knytos_aml_fault(uacpi_status status)
{
    reject(status == UACPI_STATUS_NOT_FOUND ? "not-found" :
           status == UACPI_STATUS_AML_CALL_STACK_DEPTH_LIMIT ? "call-depth" : "engine-error");
}

/* The budget includes header bytes and actual live requested allocations.
 * Allocator overhead is not measured; live and cumulative counts are bounded
 * independently. Preparation precedes publication of the new allocation. */
union allocation {
    max_align_t alignment;
    struct { size_t bytes; uint64_t magic; } record;
};
#define ALLOCATION_MAGIC 0x4b4e59414d4c414cull
void *uacpi_kernel_alloc(uacpi_size size)
{
    size_t bytes;
    union allocation *allocation;
    if (owner.failure)
        return NULL;
    if (size > SIZE_MAX - sizeof(*allocation)) {
        reject("heap-limit");
        return NULL;
    }
    bytes = sizeof(*allocation) + size;
    if (bytes > owner.heap_limit - owner.live_bytes) {
        reject("heap-limit");
        return NULL;
    }
    if (owner.live_count == MAX_LIVE_ALLOCATIONS ||
        owner.allocations == MAX_TOTAL_ALLOCATIONS) {
        reject("allocation-limit");
        return NULL;
    }
    if (monotonic_ns() >= owner.deadline_ns) {
        reject("deadline");
        return NULL;
    }
    allocation = malloc(bytes);
    if (!allocation) {
        reject("allocation-failure");
        return NULL;
    }
    allocation->record.bytes = bytes;
    allocation->record.magic = ALLOCATION_MAGIC;
    owner.live_bytes += bytes;
    owner.live_count++;
    if (owner.live_count > owner.peak_count) owner.peak_count = owner.live_count;
    owner.allocations++;
    if (owner.live_bytes > owner.peak_bytes)
        owner.peak_bytes = owner.live_bytes;
    return allocation + 1;
}
void uacpi_kernel_free(void *memory)
{
    union allocation *allocation;
    size_t bytes;
    if (!memory)
        return;
    allocation = (union allocation *)memory - 1;
    assert(allocation->record.magic == ALLOCATION_MAGIC);
    bytes = allocation->record.bytes;
    assert(owner.live_bytes >= bytes && owner.live_count);
    allocation->record.magic = 0;
    free(allocation);
    owner.live_bytes -= bytes;
    owner.live_count--;
}

_Alignas(16384) static unsigned char input_arena[INPUT_BYTES];
static struct acpi_rsdp rsdp;
static struct acpi_fadt fadt;
static unsigned char xsdt[36 + MAX_INPUTS * 8];
static struct {
    uint64_t address;
    size_t length;
    void *bytes;
} tables[MAX_INPUTS + 3];
static size_t table_count;

uacpi_status uacpi_kernel_get_rsdp(uacpi_phys_addr *address)
{
    *address = SLOT_ADDRESS(0);
    return UACPI_STATUS_OK;
}
void *uacpi_kernel_map(uacpi_phys_addr address, uacpi_size length)
{
    if (owner.table_maps_open && length && address <= UINT64_MAX - length) {
        for (size_t i = 0; i < table_count; i++) {
            uint64_t start = tables[i].address;
            if (address >= start && address + length <= start + tables[i].length)
                return (unsigned char *)tables[i].bytes + (address - start);
        }
    }
    deny("memory-access");
    return UACPI_MAP_FAILED;
}
void uacpi_kernel_unmap(void *address, uacpi_size length)
{
    /* Table views borrow the complete process owner; they never own mappings. */
    (void)address; (void)length;
}
void uacpi_kernel_log(uacpi_log_level level, const uacpi_char *message)
{
    if (level <= UACPI_LOG_WARN && owner.log_messages < 128) {
        owner.log_messages++;
        fprintf(stderr, "uACPI: %.128s", message);
    }
}
uacpi_u64 uacpi_kernel_get_nanoseconds_since_boot(void)
{
    return owner.frozen_clock ? 0 : monotonic_ns();
}
void uacpi_kernel_stall(uacpi_u8 usec) { (void)usec; deny("stall-denied"); }
void uacpi_kernel_sleep(uacpi_u64 msec) { (void)msec; deny("sleep-denied"); }

/* Single-threaded host synchronization only: there is no scheduler, IRQ or
 * worker admission. A would-block path rejects; it never simulates readiness. */
struct semaphore { uint32_t units; };
uacpi_handle uacpi_kernel_create_semaphore(uacpi_u32 units)
{
    struct semaphore *semaphore = uacpi_kernel_alloc(sizeof(*semaphore));
    if (semaphore) semaphore->units = units;
    return semaphore;
}
void uacpi_kernel_free_semaphore(uacpi_handle semaphore) { uacpi_kernel_free(semaphore); }
uacpi_status uacpi_kernel_wait_for_semaphore(uacpi_handle handle, uacpi_u16 timeout)
{
    struct semaphore *semaphore = handle;
    (void)timeout;
    if (!semaphore->units) return deny("wait-denied");
    semaphore->units--;
    return UACPI_STATUS_OK;
}
void uacpi_kernel_signal_semaphore(uacpi_handle handle)
{
    struct semaphore *semaphore = handle;
    if (semaphore->units == UINT32_MAX) { deny("semaphore-overflow"); return; }
    semaphore->units++;
}
uacpi_thread_id uacpi_kernel_get_thread_id(void) { return (void *)(uintptr_t)1; }
uacpi_interrupt_state uacpi_kernel_disable_interrupts(void) { return 0; }
void uacpi_kernel_restore_interrupts(uacpi_interrupt_state state) { (void)state; }
uacpi_handle uacpi_kernel_create_spinlock(void) { return uacpi_kernel_create_semaphore(1); }
void uacpi_kernel_free_spinlock(uacpi_handle lock) { uacpi_kernel_free(lock); }
uacpi_cpu_flags uacpi_kernel_lock_spinlock(uacpi_handle lock)
{
    (void)uacpi_kernel_wait_for_semaphore(lock, 0);
    return 0;
}
void uacpi_kernel_unlock_spinlock(uacpi_handle lock, uacpi_cpu_flags flags)
{
    (void)flags; uacpi_kernel_signal_semaphore(lock);
}
uacpi_handle uacpi_kernel_create_work_item(void) { deny("work-denied"); return NULL; }
void uacpi_kernel_free_work_item(uacpi_handle item) { (void)item; }
void uacpi_kernel_schedule_work(uacpi_work_type type, uacpi_handle item,
                                uacpi_work_handler handler, uacpi_handle context)
{
    (void)type; (void)item; (void)handler; (void)context; deny("work-denied");
}
uacpi_status uacpi_kernel_wait_for_work_completion(void) { return UACPI_STATUS_OK; }
uacpi_status uacpi_kernel_handle_firmware_request(uacpi_firmware_request *request)
{
    (void)request; return deny("firmware-request");
}
uacpi_status uacpi_kernel_install_interrupt_handler(uacpi_u32 irq,
    uacpi_interrupt_handler handler, uacpi_handle context, uacpi_handle *output)
{
    (void)irq; (void)handler; (void)context; (void)output; return deny("irq-denied");
}
uacpi_status uacpi_kernel_uninstall_interrupt_handler(uacpi_interrupt_handler handler,
                                                     uacpi_handle handle)
{
    (void)handler; (void)handle; return deny("irq-denied");
}
uacpi_status uacpi_kernel_pci_device_open(uacpi_pci_address address, uacpi_handle *output)
{
    (void)address; (void)output; return deny("pci-access");
}
void uacpi_kernel_pci_device_close(uacpi_handle device) { (void)device; }
uacpi_status uacpi_kernel_io_map(uacpi_io_addr address, uacpi_size length,
                                uacpi_handle *output)
{
    (void)address; (void)length; (void)output; return deny("io-access");
}
void uacpi_kernel_io_unmap(uacpi_handle handle) { (void)handle; }
#define IO_ACCESS(width) \
uacpi_status uacpi_kernel_io_read##width(uacpi_handle h, uacpi_size o, uacpi_u##width *v) \
{ (void)h; (void)o; (void)v; return deny("io-access"); } \
uacpi_status uacpi_kernel_io_write##width(uacpi_handle h, uacpi_size o, uacpi_u##width v) \
{ (void)h; (void)o; (void)v; return deny("io-access"); } \
uacpi_status uacpi_kernel_pci_read##width(uacpi_handle h, uacpi_size o, uacpi_u##width *v) \
{ (void)h; (void)o; (void)v; return deny("pci-access"); } \
uacpi_status uacpi_kernel_pci_write##width(uacpi_handle h, uacpi_size o, uacpi_u##width v) \
{ (void)h; (void)o; (void)v; return deny("pci-access"); }
IO_ACCESS(8)
IO_ACCESS(16)
IO_ACCESS(32)
#define MMIO_ACCESS(width) \
uacpi_u##width uacpi_kernel_mmio_read##width(void *p) \
{ (void)p; deny("memory-access"); return 0; } \
void uacpi_kernel_mmio_write##width(void *p, uacpi_u##width v) \
{ (void)p; (void)v; deny("memory-access"); }
MMIO_ACCESS(8)
MMIO_ACCESS(16)
MMIO_ACCESS(32)
MMIO_ACCESS(64)

static uacpi_table_installation_disposition deny_table_install(
    struct acpi_sdt_hdr *header, uacpi_u64 *override)
{
    (void)header; (void)override; deny("dynamic-table");
    return UACPI_TABLE_INSTALLATION_DISPOSITION_DENY;
}

static unsigned char checksum(const void *data, size_t length)
{
    const unsigned char *bytes = data;
    unsigned char sum = 0;
    for (size_t i = 0; i < length; i++) sum = (unsigned char)(sum + bytes[i]);
    return sum;
}
static void seal(struct acpi_sdt_hdr *header, const char *signature, size_t length)
{
    memcpy(header->signature, signature, 4);
    header->length = (uint32_t)length;
    header->revision = 6;
    memcpy(header->oemid, "KNYTOS", 6);
    header->checksum = 0;
    header->checksum = (unsigned char)(0 - checksum(header, length));
}
static int prepare_inputs(int count, char **paths)
{
    size_t used = 0;
    if (count < 1 || count > (int)MAX_INPUTS) return 0;
    table_count = (size_t)count + 3;
    for (int i = 0; i < count; i++) {
        FILE *file = fopen(paths[i], "rb");
        long length;
        struct acpi_sdt_hdr header;
        if (!file) return 0;
        if (fseek(file, 0, SEEK_END) || (length = ftell(file)) < 36 ||
            length > MAX_TABLE_BYTES || fseek(file, 0, SEEK_SET) ||
            (size_t)length > INPUT_BYTES - used) { fclose(file); return 0; }
        if (fread(input_arena + used, 1, (size_t)length, file) != (size_t)length) {
            fclose(file); return 0;
        }
        if (fclose(file)) return 0;
        memcpy(&header, input_arena + used, sizeof(header));
        if (header.length != (uint32_t)length ||
            memcmp(header.signature, i ? "SSDT" : "DSDT", 4) ||
            checksum(input_arena + used, (size_t)length)) return 0;
        tables[i + 3].address = SLOT_ADDRESS(i + 3);
        tables[i + 3].length = (size_t)length;
        tables[i + 3].bytes = input_arena + used;
        used += (size_t)length;
    }
    /* Synthetic reduced-hardware bootstrap descriptors only. No physical
     * address or FADT power/register policy from these headers is qualified. */
    fadt.flags = ACPI_HW_REDUCED_ACPI;
    fadt.x_dsdt = SLOT_ADDRESS(3);
    seal(&fadt.hdr, "FACP", sizeof(fadt));
    uint64_t entry = SLOT_ADDRESS(2);
    memcpy(xsdt + 36, &entry, 8);
    for (int i = 1; i < count; i++) {
        entry = SLOT_ADDRESS(i + 3);
        memcpy(xsdt + 36 + (size_t)i * 8, &entry, 8);
    }
    seal((struct acpi_sdt_hdr *)xsdt, "XSDT", 36 + (size_t)count * 8);
    memcpy(rsdp.signature, "RSD PTR ", 8);
    rsdp.revision = 2;
    rsdp.length = sizeof(rsdp);
    rsdp.xsdt_addr = SLOT_ADDRESS(1);
    rsdp.checksum = (unsigned char)(0 - checksum(&rsdp, 20));
    rsdp.extended_checksum = (unsigned char)(0 - checksum(&rsdp, sizeof(rsdp)));
    tables[0].address = SLOT_ADDRESS(0); tables[0].bytes = &rsdp; tables[0].length = sizeof(rsdp);
    tables[1].address = SLOT_ADDRESS(1); tables[1].bytes = xsdt; tables[1].length = 36 + (size_t)count * 8;
    tables[2].address = SLOT_ADDRESS(2); tables[2].bytes = &fadt; tables[2].length = sizeof(fadt);
    return 1;
}
static uacpi_status pin_tables(const char *signature)
{
    uacpi_table table;
    uacpi_status status = uacpi_table_find_by_signature(signature, &table);
    while (status == UACPI_STATUS_OK) {
        status = uacpi_table_ref(&table);
        if (status != UACPI_STATUS_OK) return status;
        status = uacpi_table_find_next_with_same_signature(&table);
    }
    return status == UACPI_STATUS_NOT_FOUND ? UACPI_STATUS_OK : status;
}
static uint64_t number(const char *text, uint64_t maximum)
{
    char *end;
    errno = 0;
    uint64_t value = strtoull(text, &end, 10);
    if (errno || !*text || *end || !value || value > maximum) {
        fputs("invalid probe limit\n", stderr); exit(2);
    }
    return value;
}
/* Copy an observation before releasing the engine borrow. Packages carry no
 * live object pointers: siblings and payload offsets index this complete owner.
 * Unknown types, aggregate bytes, nodes and recursion reject before any print. */
#define RESULT_NODES 1024u
#define RESULT_DEPTH 8u
struct result_node {
    uacpi_object_type type;
    uacpi_u64 integer;
    size_t child, next, offset, length;
    uacpi_bool namepath;
};
struct result_snapshot {
    struct result_node nodes[RESULT_NODES];
    unsigned char bytes[RESULT_BYTES];
    size_t count, used;
};
static uacpi_status snapshot_result(uacpi_object *object, unsigned depth,
                                    struct result_snapshot *snapshot, size_t *index)
{
    uacpi_status status;
    if (!object) { reject("result-type"); return UACPI_STATUS_DENIED; }
    if (depth > RESULT_DEPTH || snapshot->count == RESULT_NODES) {
        reject("result-limit"); return UACPI_STATUS_DENIED;
    }
    if (monotonic_ns() >= owner.deadline_ns) {
        reject("deadline"); return UACPI_STATUS_TIMEOUT;
    }
    *index = snapshot->count++;
    struct result_node *node = &snapshot->nodes[*index];
    node->type = uacpi_object_get_type(object);
    node->child = node->next = SIZE_MAX;
    if (node->type == UACPI_OBJECT_INTEGER)
        return uacpi_object_get_integer(object, &node->integer);
    if (node->type == UACPI_OBJECT_BUFFER || node->type == UACPI_OBJECT_STRING) {
        uacpi_data_view view;
        status = uacpi_object_get_string_or_buffer(object, &view);
        if (status != UACPI_STATUS_OK) return status;
        if (view.length > RESULT_BYTES - snapshot->used) {
            reject("result-limit"); return UACPI_STATUS_DENIED;
        }
        node->offset = snapshot->used;
        node->length = view.length;
        node->namepath = node->type == UACPI_OBJECT_STRING && uacpi_object_is_aml_namepath(object);
        if (view.length) memcpy(snapshot->bytes + snapshot->used, view.const_bytes, view.length);
        snapshot->used += view.length;
        return UACPI_STATUS_OK;
    }
    if (node->type == UACPI_OBJECT_PACKAGE) {
        uacpi_object_array values;
        status = uacpi_object_get_package(object, &values);
        if (status != UACPI_STATUS_OK) return status;
        if (values.count > RESULT_NODES - snapshot->count) {
            reject("result-limit"); return UACPI_STATUS_DENIED;
        }
        size_t previous = SIZE_MAX;
        for (size_t i = 0; i < values.count; i++) {
            size_t child;
            status = snapshot_result(values.objects[i], depth + 1, snapshot, &child);
            if (status != UACPI_STATUS_OK) return status;
            if (previous == SIZE_MAX) node->child = child;
            else snapshot->nodes[previous].next = child;
            previous = child;
        }
        return UACPI_STATUS_OK;
    }
    reject("result-type");
    return UACPI_STATUS_DENIED;
}
static void print_result(const struct result_snapshot *snapshot, size_t index)
{
    const struct result_node *node = &snapshot->nodes[index];
    printf("\"kind\":%u", (unsigned)node->type);
    if (node->type == UACPI_OBJECT_INTEGER)
        printf(",\"integer\":%" PRIu64, (uint64_t)node->integer);
    else if (node->type == UACPI_OBJECT_PACKAGE) {
        fputs(",\"package\":[", stdout);
        for (size_t child = node->child; child != SIZE_MAX; child = snapshot->nodes[child].next) {
            if (child != node->child) putchar(',');
            putchar('{'); print_result(snapshot, child); putchar('}');
        }
        putchar(']');
    } else {
        fputs(",\"hex\":\"", stdout);
        for (size_t i = 0; i < node->length; i++) printf("%02x", snapshot->bytes[node->offset + i]);
        putchar('"');
        if (node->type == UACPI_OBJECT_STRING)
            printf(",\"namepath\":%s", node->namepath ? "true" : "false");
    }
}
#include "namespace_probe.h"
int main(int argc, char **argv)
{
    uacpi_status status = UACPI_STATUS_OK;
    uacpi_object *result = NULL;
    struct result_snapshot snapshot = { 0 };
    struct namespace_snapshot namespace = { 0 };
    uacpi_namespace_node *query = NULL, *scope = NULL;
    size_t root = 0;
    if (argc < 8) return 2;
    int resolve_namespace = strncmp(argv[1], "@namespace:", 11) == 0;
    const char *path = argv[1] + (resolve_namespace ? 11 : 0);
    owner.dispatch_limit = number(argv[2], 10000000);
    owner.heap_limit = (size_t)number(argv[3], 16 * 1024 * 1024);
    owner.deadline_ns = monotonic_ns() + number(argv[4], 10000) * 1000000;
    unsigned depth = (unsigned)number(argv[5], 256);
    owner.frozen_clock = !strcmp(argv[6], "frozen");
    if (strcmp(argv[6], "frozen") && strcmp(argv[6], "real")) return 2;
    if (!prepare_inputs(argc - 7, argv + 7)) reject("input");
    long page = sysconf(_SC_PAGESIZE);
    if (page <= 0 || (uintptr_t)input_arena % (size_t)page ||
        INPUT_BYTES % (size_t)page || mprotect(input_arena, INPUT_BYTES, PROT_READ))
        reject("input-protection");
    owner.table_maps_open = 1;
    if (!owner.failure) {
        uacpi_context_set_max_call_stack_depth(depth);
        uacpi_context_set_loop_timeout(1);
        status = uacpi_initialize(UACPI_FLAG_NO_ACPI_MODE | UACPI_FLAG_NO_OSI | UACPI_FLAG_BAD_CSUM_FATAL |
                                  UACPI_FLAG_BAD_TBL_SIGNATURE_FATAL | UACPI_FLAG_PROACTIVE_TBL_CSUM);
    }
    if (!owner.failure && status == UACPI_STATUS_OK) status = pin_tables("DSDT");
    if (!owner.failure && status == UACPI_STATUS_OK) status = pin_tables("SSDT");
    owner.table_maps_open = 0;
    if (!owner.failure && status == UACPI_STATUS_OK)
        status = uacpi_set_table_installation_handler(deny_table_install);
    if (!owner.failure && status == UACPI_STATUS_OK) status = uacpi_namespace_load();
    if (!owner.failure && status == UACPI_STATUS_OK && resolve_namespace)
        status = namespace_query(path, &query, &scope);
    if (!owner.failure && status == UACPI_STATUS_OK)
        status = uacpi_eval_simple(resolve_namespace ? query : NULL,
                                   resolve_namespace ? NULL : path, &result);
    if (!owner.failure && status == UACPI_STATUS_OK && result) {
        status = snapshot_result(result, 1, &snapshot, &root);
    } else if (!owner.failure && status == UACPI_STATUS_OK) reject("engine-error");
    if (!owner.failure && status == UACPI_STATUS_OK && resolve_namespace)
        status = snapshot_namespace(query, scope, result, &snapshot, &namespace);
    if (status != UACPI_STATUS_OK) knytos_aml_fault(status);
    if (!owner.failure) {
        uacpi_object_unref(result);
        result = NULL;
        uacpi_state_reset();
        if (owner.live_bytes || owner.live_count) reject("cleanup-incomplete");
    }
    if (!owner.failure && monotonic_ns() >= owner.deadline_ns) reject("deadline");
    if (owner.failure) {
        printf("{\"accepted\":false,\"reason\":\"%s\",", owner.failure);
    } else {
        fputs("{\"accepted\":true,", stdout);
        print_result(&snapshot, root);
        putchar(',');
        if (resolve_namespace) {
            fputs("\"namespace\":", stdout);
            print_namespace(&snapshot, &namespace);
            putchar(',');
        }
    }
    printf("\"status\":%u,\"peak_allocations\":%zu,\"retained_allocations\":%zu,",
           (unsigned)status, owner.peak_count, owner.live_count);
    printf("\"dispatches\":%" PRIu64 ",\"peak_bytes\":%zu,\"retained_bytes\":%zu,"
           "\"allocations\":%zu,\"denied_accesses\":%u}\n",
           owner.dispatches, owner.peak_bytes, owner.live_bytes,
           owner.allocations, owner.denied_accesses);
    return owner.failure ? 1 : 0;
}
