/* Host-only harness for the exact freestanding adapter. No native admission. */
#include "adapter.h"
#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <uacpi/acpi.h>
#include <uacpi/context.h>
#include <uacpi/kernel_api.h>
#include <uacpi/tables.h>
#include <uacpi/uacpi.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "check failed: %s:%d: %s\n", __FILE__, __LINE__, #x); abort(); } } while (0)
_Alignas(16384) static unsigned char inputs[4][65536];
static uint64_t now = 100;
static bool clock_ok = true, reenter;
static bool real_clock;
static bool clock_ns(void *context, uint64_t *value)
{
    CHECK(context == &now);
    if (real_clock) {
        struct timespec ts;
        if (clock_gettime(CLOCK_MONOTONIC, &ts)) return false;
        *value = (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
        return true;
    }
    if (reenter) uacpi_kernel_get_nanoseconds_since_boot();
    *value = now;
    return clock_ok;
}
static struct knytos_aml_span spans[4];
static struct knytos_aml_config config;
static struct knytos_aml_stats stats(void)
{
    struct knytos_aml_stats s;
    knytos_aml_adapter_stats(&s);
    return s;
}
static void setup(void)
{
    spans[0] = (struct knytos_aml_span){0x10000, inputs[0], sizeof(struct acpi_rsdp)};
    config = (struct knytos_aml_config){spans, 1, 0x10000, clock_ns, &now,
        KNYTOS_AML_BUDGET_NS, KNYTOS_AML_DISPATCHES, KNYTOS_AML_HEAP_BYTES,
        KNYTOS_AML_LIVE_ALLOCATIONS, KNYTOS_AML_TOTAL_ALLOCATIONS};
}
static void begin(void) { CHECK(knytos_aml_adapter_begin(&config)); }
static void clean(void)
{
    CHECK(knytos_aml_adapter_seal_inputs());
    CHECK(knytos_aml_adapter_finish());
}
static void checksum(void *data, size_t length, size_t index)
{
    unsigned char *p = data, sum = 0;
    p[index] = 0;
    for (size_t i = 0; i < length; i++) sum = (unsigned char)(sum + p[i]);
    p[index] = (unsigned char)(0 - sum);
}
static void seal(struct acpi_sdt_hdr *h, const char *sig, size_t length)
{
    memcpy(h->signature, sig, 4);
    h->length = (uint32_t)length;
    h->revision = 6;
    memcpy(h->oemid, "KNYTOS", 6);
    checksum(h, length, 9);
}
static void engine_input(const char *path)
{
    FILE *f = fopen(path, "rb"); CHECK(f);
    size_t length = fread(inputs[3], 1, sizeof(inputs[3]), f);
    CHECK(!ferror(f) && feof(f) && fclose(f) == 0 && length >= 36);
    CHECK(length == ((struct acpi_sdt_hdr *)inputs[3])->length);
    struct acpi_rsdp *rsdp = (void *)inputs[0];
    struct acpi_fadt *fadt = (void *)inputs[2];
    memcpy(rsdp->signature, "RSD PTR ", 8);
    rsdp->revision = 2;
    rsdp->length = sizeof(*rsdp);
    rsdp->xsdt_addr = 0x20000;
    checksum(rsdp, 20, 8);
    checksum(rsdp, sizeof(*rsdp), 32);
    uint64_t entry = 0x30000;
    memcpy(inputs[1] + 36, &entry, 8);
    seal((void *)inputs[1], "XSDT", 44);
    fadt->flags = ACPI_HW_REDUCED_ACPI;
    fadt->x_dsdt = 0x40000;
    seal(&fadt->hdr, "FACP", sizeof(*fadt));
    spans[1] = (struct knytos_aml_span){0x20000, inputs[1], 44};
    spans[2] = (struct knytos_aml_span){0x30000, inputs[2], sizeof(*fadt)};
    spans[3] = (struct knytos_aml_span){0x40000, inputs[3], length};
    config.span_count = 4;
    long page = sysconf(_SC_PAGESIZE);
    CHECK(page > 0 && sizeof(inputs) % (size_t)page == 0);
    CHECK(mprotect(inputs, sizeof(inputs), PROT_READ) == 0);
}
static uacpi_table_installation_disposition no_install(struct acpi_sdt_hdr *h, uacpi_u64 *override)
{
    (void)h; (void)override;
    knytos_aml_fault(UACPI_STATUS_DENIED);
    return UACPI_TABLE_INSTALLATION_DISPOSITION_DENY;
}
static void engine(const char *path, const char *method, enum knytos_aml_failure expected)
{
    engine_input(path);
    real_clock = true;
    if (!strcmp(method, "\\LOOP")) config.dispatch_limit = 20000;
    begin();
    uacpi_context_set_max_call_stack_depth(16);
    uacpi_context_set_loop_timeout(1);
    uacpi_status status = uacpi_initialize(UACPI_FLAG_NO_ACPI_MODE | UACPI_FLAG_NO_OSI |
        UACPI_FLAG_BAD_CSUM_FATAL | UACPI_FLAG_BAD_TBL_SIGNATURE_FATAL | UACPI_FLAG_PROACTIVE_TBL_CSUM);
    CHECK(status == UACPI_STATUS_OK);
    uacpi_table table;
    CHECK(uacpi_table_find_by_signature("DSDT", &table) == UACPI_STATUS_OK);
    CHECK(uacpi_table_ref(&table) == UACPI_STATUS_OK);
    CHECK(knytos_aml_adapter_seal_inputs());
    CHECK(uacpi_set_table_installation_handler(no_install) == UACPI_STATUS_OK);
    status = uacpi_namespace_load();
    uacpi_object *result = NULL;
    if (status == UACPI_STATUS_OK && stats().failure == KNYTOS_AML_OK)
        status = uacpi_eval_simple(NULL, method, &result);
    if (status != UACPI_STATUS_OK) knytos_aml_fault(status);
    if (expected == KNYTOS_AML_OK) {
        CHECK(status == UACPI_STATUS_OK && result && stats().failure == KNYTOS_AML_OK);
        if (!strcmp(method, "\\MAIN")) {
            uacpi_u64 value;
            CHECK(uacpi_object_get_integer(result, &value) == UACPI_STATUS_OK && value == 42);
        } else CHECK(uacpi_object_get_type(result) == UACPI_OBJECT_BUFFER);
        uacpi_object_unref(result);
        uacpi_state_reset();
        CHECK(knytos_aml_adapter_finish());
        CHECK(!stats().live_bytes && !stats().live_allocations && !stats().views);
    } else {
        fprintf(stderr, "engine failure=%u expected=%u status=%u\n", (unsigned)stats().failure, (unsigned)expected, (unsigned)status);
        CHECK(stats().failure == expected);
        struct knytos_aml_stats before = stats();
        /* Accepted state remains private until process/domain retirement. */
        if (result) uacpi_object_unref(result);
        CHECK(!knytos_aml_adapter_finish());
        CHECK(stats().failure == before.failure && stats().live_allocations == before.live_allocations);
        CHECK(!knytos_aml_adapter_begin(&config));
    }
}
static enum knytos_aml_failure expected_failure(const char *name)
{
    static const struct { const char *name; enum knytos_aml_failure value; } names[] = {
        {"ok", KNYTOS_AML_OK}, {"dispatch", KNYTOS_AML_DISPATCH}, {"engine", KNYTOS_AML_ENGINE},
        {"heap", KNYTOS_AML_HEAP}, {"input", KNYTOS_AML_INPUT}, {"hardware", KNYTOS_AML_HARDWARE},
        {"wait", KNYTOS_AML_WAIT}, {"opcode", KNYTOS_AML_OPCODE}
    };
    for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); i++)
        if (!strcmp(name, names[i].name)) return names[i].value;
    CHECK(false);
    return KNYTOS_AML_CONFIG;
}
int main(int argc, char **argv)
{
    CHECK(argc >= 2);
    setup();
    const char *test = argv[1];
    enum knytos_aml_failure expected = KNYTOS_AML_OK;
    if (!strcmp(test, "before-begin")) {
        CHECK(!uacpi_kernel_alloc(1)); expected = KNYTOS_AML_LIFECYCLE;
        CHECK(!knytos_aml_adapter_begin(&config));
    } else if (!strncmp(test, "engine:", 7)) {
        CHECK(argc == 4);
        expected = expected_failure(argv[3]);
        engine(argv[2], test + 7, expected);
    } else if (!strcmp(test, "allocator")) {
        begin();
        void *a = uacpi_kernel_alloc(17), *b = uacpi_kernel_alloc(33), *c = uacpi_kernel_alloc(65);
        CHECK(a && b && c && (uintptr_t)a % _Alignof(max_align_t) == 0);
        memset(a, 42, 17); memset(b, 23, 33); memset(c, 56, 65);
        uacpi_kernel_free(b);
        void *d = uacpi_kernel_alloc(33); CHECK(d == b);
        for (size_t i = 0; i < 33; i++) CHECK(((unsigned char *)d)[i] == 0);
        CHECK(((unsigned char *)a)[16] == 42 && ((unsigned char *)c)[64] == 56);
        uacpi_kernel_free(c); uacpi_kernel_free(a); uacpi_kernel_free(d);
        void *z = uacpi_kernel_alloc(0); CHECK(z); uacpi_kernel_free(z);
        clean();
    } else if (!strcmp(test, "allocator-churn")) {
        static void *live[128];
        begin();
        for (size_t round = 0; round < 100; round++) {
            for (size_t i = 0; i < 128; i++) {
                live[i] = uacpi_kernel_alloc((i * 13 + round) % 2048);
                CHECK(live[i]);
            }
            for (size_t i = 1; i < 128; i += 2) uacpi_kernel_free(live[i]);
            for (size_t i = 0; i < 128; i += 2) uacpi_kernel_free(live[i]);
        }
        clean();
    } else if (!strcmp(test, "allocator-capacity")) {
        static void *live[KNYTOS_AML_LIVE_ALLOCATIONS];
        begin();
        void *whole = uacpi_kernel_alloc(KNYTOS_AML_HEAP_BYTES); CHECK(whole);
        uacpi_kernel_free(whole);
        for (size_t i = 0; i < KNYTOS_AML_LIVE_ALLOCATIONS; i++) {
            live[i] = uacpi_kernel_alloc(1); CHECK(live[i]);
        }
        for (size_t i = KNYTOS_AML_LIVE_ALLOCATIONS; i > 0; i--) uacpi_kernel_free(live[i - 1]);
        CHECK(stats().allocations == KNYTOS_AML_LIVE_ALLOCATIONS + 1);
        clean();
    } else if (!strcmp(test, "sync")) {
        begin();
        uacpi_handle s = uacpi_kernel_create_semaphore(1), a = uacpi_kernel_create_spinlock(), b = uacpi_kernel_create_spinlock();
        CHECK(s && a && b);
        CHECK(uacpi_kernel_wait_for_semaphore(s, 0xffff) == UACPI_STATUS_OK);
        uacpi_kernel_signal_semaphore(s);
        uacpi_cpu_flags x = uacpi_kernel_lock_spinlock(a), y = uacpi_kernel_lock_spinlock(b);
        uacpi_kernel_unlock_spinlock(b, y); uacpi_kernel_unlock_spinlock(a, x);
        uacpi_kernel_free_spinlock(a); uacpi_kernel_free_spinlock(b); uacpi_kernel_free_semaphore(s);
        clean();
    } else if (!strcmp(test, "views")) {
        begin();
        void *p = uacpi_kernel_map(0x10001, 7);
        CHECK(p == inputs[0] + 1 && uacpi_kernel_map(0x10001, 7) == p);
        CHECK(stats().views == 2);
        CHECK(knytos_aml_adapter_seal_inputs());
        uacpi_kernel_unmap(p, 7); uacpi_kernel_unmap(p, 7);
        CHECK(knytos_aml_adapter_finish());
    } else if (!strncmp(test, "config-", 7)) {
        if (!strcmp(test, "config-overlap")) { spans[1] = spans[0]; config.span_count = 2; }
        else if (!strcmp(test, "config-virtual-overlap")) { spans[1] = spans[0]; spans[1].address += 0x10000; config.span_count = 2; }
        else if (!strcmp(test, "config-overflow")) spans[0].address = UINT64_MAX - 1;
        else if (!strcmp(test, "config-rsdp")) config.rsdp_address++;
        else if (!strcmp(test, "config-limit")) config.live_limit++;
        else if (!strcmp(test, "config-clock")) config.clock_ns = NULL;
        else CHECK(false);
        expected = KNYTOS_AML_CONFIG; CHECK(!knytos_aml_adapter_begin(&config));
    } else {
        if (!strcmp(test, "live-limit")) config.live_limit = 1;
        if (!strcmp(test, "total-limit")) config.allocation_limit = 1;
        if (!strcmp(test, "heap-limit")) config.heap_limit = 16;
        if (!strcmp(test, "dispatch-limit")) config.dispatch_limit = 1;
        if (!strcmp(test, "clock-overflow")) now = UINT64_MAX - 1;
        if (!strcmp(test, "clock-start-failure")) clock_ok = false;
        if (!strcmp(test, "clock-reentrant")) reenter = true;
        bool started = knytos_aml_adapter_begin(&config);
        if (!strncmp(test, "clock-", 6)) {
            expected = KNYTOS_AML_CLOCK;
            if (!strcmp(test, "clock-backwards")) { CHECK(started); now--; uacpi_kernel_get_nanoseconds_since_boot(); }
            else if (!strcmp(test, "clock-failure")) { CHECK(started); clock_ok = false; knytos_aml_checkpoint(); }
            else CHECK(!started);
        } else {
            CHECK(started);
            if (!strcmp(test, "live-limit")) { CHECK(uacpi_kernel_alloc(1)); CHECK(!uacpi_kernel_alloc(1)); expected = KNYTOS_AML_ALLOCATION_LIMIT; }
            else if (!strcmp(test, "total-limit")) { void *p = uacpi_kernel_alloc(1); uacpi_kernel_free(p); CHECK(!uacpi_kernel_alloc(1)); expected = KNYTOS_AML_ALLOCATION_LIMIT; }
            else if (!strcmp(test, "heap-limit")) { CHECK(!uacpi_kernel_alloc(17)); expected = KNYTOS_AML_HEAP; }
            else if (!strcmp(test, "size-overflow")) { CHECK(!uacpi_kernel_alloc(SIZE_MAX)); expected = KNYTOS_AML_HEAP; }
            else if (!strcmp(test, "double-free")) { void *p = uacpi_kernel_alloc(1); uacpi_kernel_free(p); uacpi_kernel_free(p); expected = KNYTOS_AML_FREE; }
            else if (!strcmp(test, "foreign-free")) { uacpi_kernel_free((void *)1); expected = KNYTOS_AML_FREE; }
            else if (!strcmp(test, "wrong-kind")) { uacpi_kernel_free(uacpi_kernel_create_spinlock()); expected = KNYTOS_AML_FREE; }
            else if (!strcmp(test, "deadline")) { now += config.budget_ns; knytos_aml_checkpoint(); expected = KNYTOS_AML_DEADLINE; }
            else if (!strcmp(test, "dispatch-limit")) { CHECK(knytos_aml_checkpoint() == UACPI_STATUS_OK); CHECK(knytos_aml_checkpoint() != UACPI_STATUS_OK); expected = KNYTOS_AML_DISPATCH; }
            else if (!strcmp(test, "map-closed")) { CHECK(knytos_aml_adapter_seal_inputs()); CHECK(uacpi_kernel_map(0x10000, 1) == UACPI_MAP_FAILED); expected = KNYTOS_AML_INPUT; }
            else if (!strcmp(test, "map-crossing")) { CHECK(uacpi_kernel_map(0x10001, sizeof(struct acpi_rsdp)) == UACPI_MAP_FAILED); expected = KNYTOS_AML_INPUT; }
            else if (!strcmp(test, "map-overflow")) { CHECK(uacpi_kernel_map(UINT64_MAX, 2) == UACPI_MAP_FAILED); expected = KNYTOS_AML_INPUT; }
            else if (!strcmp(test, "unmap-foreign")) { uacpi_kernel_unmap((void *)1, 1); expected = KNYTOS_AML_VIEW; }
            else if (!strcmp(test, "unmap-size")) { void *p = uacpi_kernel_map(0x10000, 1); uacpi_kernel_unmap(p, 2); expected = KNYTOS_AML_VIEW; }
            else if (!strcmp(test, "map-limit")) { for (unsigned i = 0; i < 1024; i++) CHECK(uacpi_kernel_map(0x10000, 1) != UACPI_MAP_FAILED); CHECK(uacpi_kernel_map(0x10000, 1) == UACPI_MAP_FAILED); expected = KNYTOS_AML_VIEW; }
            else if (!strcmp(test, "would-block")) { CHECK(uacpi_kernel_wait_for_semaphore(uacpi_kernel_create_semaphore(0), 0xffff) != UACPI_STATUS_OK); expected = KNYTOS_AML_WAIT; }
            else if (!strcmp(test, "semaphore-overflow")) { uacpi_kernel_signal_semaphore(uacpi_kernel_create_semaphore(UINT32_MAX)); expected = KNYTOS_AML_SYNC; }
            else if (!strcmp(test, "recursive-spin")) { void *p = uacpi_kernel_create_spinlock(); uacpi_kernel_lock_spinlock(p); uacpi_kernel_lock_spinlock(p); expected = KNYTOS_AML_SYNC; }
            else if (!strcmp(test, "irq-order")) { uacpi_kernel_disable_interrupts(); uacpi_kernel_restore_interrupts(1); expected = KNYTOS_AML_SYNC; }
            else if (!strcmp(test, "held-spin-free")) { void *p = uacpi_kernel_create_spinlock(); uacpi_kernel_lock_spinlock(p); uacpi_kernel_free_spinlock(p); expected = KNYTOS_AML_SYNC; }
            else if (!strcmp(test, "mmio")) {
                CHECK(!uacpi_kernel_mmio_read8((void *)1) && !uacpi_kernel_mmio_read16((void *)1) &&
                      !uacpi_kernel_mmio_read32((void *)1) && !uacpi_kernel_mmio_read64((void *)1));
                uacpi_kernel_mmio_write8((void *)1, 2); uacpi_kernel_mmio_write16((void *)1, 2);
                uacpi_kernel_mmio_write32((void *)1, 2); uacpi_kernel_mmio_write64((void *)1, 2);
                expected = KNYTOS_AML_HARDWARE;
            }
            else if (!strcmp(test, "pci")) {
                uacpi_pci_address address = {0};
                uacpi_kernel_pci_device_open(address, (void *)1);
                uacpi_kernel_pci_read8((void *)1, 0, (void *)1); uacpi_kernel_pci_read16((void *)1, 0, (void *)1);
                uacpi_kernel_pci_read32((void *)1, 0, (void *)1); uacpi_kernel_pci_write8((void *)1, 0, 1);
                uacpi_kernel_pci_write16((void *)1, 0, 1); uacpi_kernel_pci_write32((void *)1, 0, 1);
                uacpi_kernel_pci_device_close((void *)1); expected = KNYTOS_AML_HARDWARE;
            }
            else if (!strcmp(test, "io")) {
                uacpi_kernel_io_map(1, 1, (void *)1); uacpi_kernel_io_read8((void *)1, 0, (void *)1);
                uacpi_kernel_io_read16((void *)1, 0, (void *)1); uacpi_kernel_io_read32((void *)1, 0, (void *)1);
                uacpi_kernel_io_write8((void *)1, 0, 1); uacpi_kernel_io_write16((void *)1, 0, 1);
                uacpi_kernel_io_write32((void *)1, 0, 1); uacpi_kernel_io_unmap((void *)1);
                expected = KNYTOS_AML_HARDWARE;
            }
            else if (!strcmp(test, "async")) {
                CHECK(!uacpi_kernel_create_work_item());
                uacpi_kernel_schedule_work(UACPI_WORK_NOTIFICATION, (void *)1, (uacpi_work_handler)1, (void *)1);
                uacpi_kernel_free_work_item((void *)1); expected = KNYTOS_AML_ASYNC;
            }
            else if (!strcmp(test, "irq")) {
                uacpi_kernel_install_interrupt_handler(1, (uacpi_interrupt_handler)1, (void *)1, (void *)1);
                uacpi_kernel_uninstall_interrupt_handler((uacpi_interrupt_handler)1, (void *)1);
                expected = KNYTOS_AML_HARDWARE;
            }
            else if (!strcmp(test, "sleep")) { uacpi_kernel_sleep(1); expected = KNYTOS_AML_WAIT; }
            else if (!strcmp(test, "firmware")) { uacpi_kernel_handle_firmware_request((void *)1); expected = KNYTOS_AML_FIRMWARE; }
            else if (!strcmp(test, "failure-retention")) {
                void *p = uacpi_kernel_alloc(17), *v = uacpi_kernel_map(0x10000, 1);
                CHECK(p && v != UACPI_MAP_FAILED);
                struct knytos_aml_stats before = stats();
                uacpi_kernel_stall(1); uacpi_kernel_free(p); uacpi_kernel_unmap(v, 1);
                CHECK(stats().live_allocations == before.live_allocations && stats().live_bytes == before.live_bytes && stats().views == before.views);
                expected = KNYTOS_AML_WAIT;
            }
            else if (!strcmp(test, "incomplete")) { CHECK(uacpi_kernel_alloc(1)); CHECK(knytos_aml_adapter_seal_inputs()); CHECK(!knytos_aml_adapter_finish()); expected = KNYTOS_AML_INCOMPLETE; }
            else if (!strcmp(test, "begin-twice")) { CHECK(!knytos_aml_adapter_begin(&config)); expected = KNYTOS_AML_LIFECYCLE; }
            else CHECK(false);
        }
        struct knytos_aml_stats before = stats();
        CHECK(before.failure == expected);
        CHECK(!knytos_aml_adapter_seal_inputs() && !knytos_aml_adapter_finish());
        CHECK(!uacpi_kernel_alloc(1)); uacpi_kernel_free((void *)1);
        CHECK(stats().failure == expected && stats().live_allocations == before.live_allocations && stats().live_bytes == before.live_bytes);
    }
    struct knytos_aml_stats s = stats();
    CHECK(s.failure == expected);
    printf("{\"failure\":%u,\"dispatches\":%" PRIu64 ",\"peak_bytes\":%zu,\"retained_bytes\":%zu,\"retained_allocations\":%zu,\"views\":%zu}\n",
        (unsigned)s.failure, s.dispatches, s.peak_bytes, s.live_bytes, s.live_allocations, s.views);
    return 0;
}
