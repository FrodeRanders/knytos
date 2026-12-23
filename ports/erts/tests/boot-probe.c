/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include "knytos.h"
#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_vm.h"
#include "beam_load.h"
#include "beam_file.h"
#include "code_ix.h"
#include "erl_map.h"
#include "erl_iolist.h"
#include "erl_async.h"
#include "dist.h"
#include "erl_db.h"
#include "erl_printf_term.h"
#include "erts_alloc_bootstrap.h"
#include "erts_early_init.h"
#include "erts_vm_foundation.h"
#include "erts_process_core.h"
#include "erts_scheduler_layout.h"
#include "erts_post_scheduler.h"
#include "erts_code_foundation.h"
#include "erts_atom_core.h"
#include "erts_table_core.h"
#include "erts_bif_core.h"
#include "erts_trace_metadata.h"
#include "erts_code_lifecycle.h"
#include "boot-probe-module.h"
#ifdef ERTS_KNYTOS_CLOCK_REACTOR
#include "erts_clock_reactor.h"
#endif

#ifndef ERTS_KNYTOS_BOOT_PROBE
#error "This entry point requires the isolated experimental BEAM profile"
#endif
#ifdef ERTS_KNYTOS_SMP_PROBE
#include "erts_smp_probe.h"
#endif

/* Only the fixed service builtins are registered; no external NIF loader.
 * Module bytes are covered by the signed executable without ambient search.
 * Preload's upstream ABI is mutable; the loader only reads this const array. */
#ifdef KNYTOS_BOOT_SYSTEM_PROCESSES
extern ErlNifEntry *zlib_nif_init(void);
extern ErlNifEntry *erl_tracer_nif_init(void);
extern ErlNifEntry *prim_buffer_nif_init(void);
static void *native_zlib_init(void) { return zlib_nif_init(); }
static void *native_tracer_init(void) { return erl_tracer_nif_init(); }
static void *native_buffer_init(void) { return prim_buffer_nif_init(); }
#endif
ErtsStaticNif erts_static_nif_tab[] = {
#ifdef KNYTOS_BOOT_SYSTEM_PROCESSES
    {native_zlib_init, 0, THE_NON_VALUE, NULL},
    {native_tracer_init, 0, THE_NON_VALUE, NULL},
    {native_buffer_init, 0, THE_NON_VALUE, NULL},
#endif
    {NULL, 0, THE_NON_VALUE, NULL}
};
static Preload preloads[] = {
    {"erlang", sizeof(erlang_code), (unsigned char *)erlang_code}, KNYTOS_EXTRA_PRELOADS
    {KNYTOS_PROBE_MODULE, sizeof(probe_code), (unsigned char *)probe_code},
    {NULL, 0, NULL}
};
Preload *sys_preloaded(void) { return preloads; }

/* Explicit unsupported interfaces, not replacement VM implementations. */
Eterm erts_mmap_debug_info(Process *p)
{
    (void)p;
    erts_thr_fatal_error(ENOTSUP, "native mmap debug information unavailable");
}
Uint erts_sys_misc_mem_sz(void)
{
    erts_thr_fatal_error(ENOTSUP, "native miscellaneous memory accounting unavailable");
}

void erts_sys_scheduler_init(void)
{
    /* Native workers enter with admitted stacks and isolated FP state.
     * There is no Unix signal stack or handler to install. */
    uint64_t fpcr, fpsr;
    __asm__ __volatile__("mrs %0, fpcr\n\tmrs %1, fpsr" : "=r"(fpcr), "=r"(fpsr));
    if (fpcr || fpsr)
        erts_thr_fatal_error(EINVAL, "native scheduler FP entry state");
}

static void note(const char *text)
{
    uint32_t truncated = 0;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO, "erts.boot", 9,
                            text, strlen(text), &truncated) == KNYTOS_OK);
    assert(!truncated);
}

extern void erts_knytos_boot_dispatcher(void);

#ifdef ERTS_KNYTOS_STOP_PROBE
#include "erl_trace.h"
#include "erl_port.h"
/* Startup is the only writer and the sole poller. No process pointer or
 * backend lock survives the handoff to the system message dispatcher. */
static struct {
    Eterm init, message;
    struct knytos_shutdown_request original;
    uint64_t earliest;
    int sent, node_observed;
} stop;

#ifdef ERTS_KNYTOS_JOIN_PROBE
int knytos_stop_checkpoint(uint64_t *deadline);
#include "join-probe.h"
#endif

int knytos_stop_checkpoint(uint64_t *deadline)
{
    struct knytos_shutdown_request request;
    int status = knytos_shutdown_request(&request);
    if (!stop.sent && status == KNYTOS_UNAVAILABLE) return 0;
    assert(status == KNYTOS_OK);
    if (!stop.sent) {
        stop.original = request;
        stop.earliest = request.deadline_ms;
    }
    if (request.deadline_ms < stop.earliest) stop.earliest = request.deadline_ms;
    uint64_t now;
    assert(knytos_clock_monotonic_ns(&now) == KNYTOS_OK);
    if (now / 1000000 >= stop.earliest)
        erts_thr_fatal_error(ETIMEDOUT, "native stop deadline expired");
    if (!stop.sent) {
        char text[128];
        int n = snprintf(text,sizeof(text),"BEAM stop dispatch reason=%u deadline_ms=%llu",
                         stop.original.reason,(unsigned long long)stop.original.deadline_ms);
        assert(n > 0 && (size_t)n < sizeof(text));
        note(text);
        stop.sent = 1;
#ifdef ERTS_KNYTOS_RPC_STOP_PROBE
        rpc_cancel();
#endif
#ifdef ERTS_KNYTOS_JOIN_PROBE
        atomic_store_explicit(&cohort.dispatched, 1, memory_order_release);
#endif
        erts_send_sys_msg_proc(am_system,stop.init,stop.message,NULL);
    }
    if (!stop.node_observed &&
        stop.original.reason == KNYTOS_SHUTDOWN_DEPLOYMENT_RETIRED &&
        request.reason == KNYTOS_SHUTDOWN_NODE_SHUTDOWN) {
        char text[128];
        /* Report both values so the local minimum cannot hide a request
         * that incorrectly extends the original deployment deadline. */
        int n = snprintf(text, sizeof(text),
                         "BEAM stop update reason=%u deadline_ms=%llu request_ms=%llu",
                         request.reason, (unsigned long long)stop.earliest,
                         (unsigned long long)request.deadline_ms);
        assert(n > 0 && (size_t)n < sizeof(text));
        note(text);
        stop.node_observed = 1;
    }
    *deadline = stop.earliest;
    return 1;
}
#endif

int main(void)
{
#ifdef ERTS_KNYTOS_STOP_PROBE
    assert(knytos_shutdown_via_reactor() == KNYTOS_OK);
#endif
#ifdef ERTS_KNYTOS_SMP_PROBE
    ethr_tid rejected = {99,99};
    assert(knytos_thread_slot_capacity() >= 6);
    assert(knytos_smp_thr_create(&rejected,NULL,NULL,NULL,2) == EINVAL);
    assert(knytos_smp_thr_create(&rejected,NULL,NULL,NULL,0) == EINVAL);
    assert(rejected.slot == 99 && rejected.generation == 99);
#endif
    unsigned count;
    const char *const *profile = erts_knytos_early_profile(&count);
    char *args[ERTS_KNYTOS_ARGUMENT_CAPACITY + 1] = {0};
    for (unsigned i = 0; i < count; ++i) args[i] = (char *)profile[i];
    int argc = count;
    assert(erts_knytos_early_init(&argc, args) == -ENOTSUP);
    erts_printf_eterm_func = erts_printf_term;
    note("BEAM probe: early startup complete");

    erts_knytos_init_vm_foundation();
    erts_knytos_init_process_core(-1, 1024, 0);
    erts_knytos_init_scheduler_layout();
    erts_knytos_init_post_scheduler();
    erts_knytos_init_code_foundation();
    init_atom_table();
    erts_error_logger_warnings = am_warning;
    erts_knytos_init_table_core();
    erts_knytos_init_bif_core();
    init_load();
    erts_knytos_init_trace_metadata();
    erts_knytos_init_code_lifecycle(64);
    note("BEAM probe: constructors complete; initializing actual interpreter");
    init_emulator();
    note("BEAM probe: actual interpreter initialized");

    erts_ptab_init();
    erts_init_binary();
    erts_init_iolist();
#ifdef ERTS_KNYTOS_STOP_PROBE
    /* init:clear_system enumerates ports even on this driverless profile.
     * Use the real OTP index and list lock from erts_init_io, without
     * registering Unix drivers. The table lives with the complete VM. */
    UWord port_bytes = ERTS_ALC_DATA_ALIGN_SIZE(sizeof(Port))
        + ERTS_ALC_DATA_ALIGN_SIZE(sizeof(ErtsPortTaskBusyPortQ))
        + 10 + sizeof(erts_mtx_t);
    erts_ptab_init_table(&erts_port, ERTS_ALC_T_PORT_TABLE, NULL,
        (ErtsPTabElementCommon *)&erts_invalid_port.common,
        ERTS_MIN_PORTS, port_bytes, "port_table", 0, 1);
#endif
    erts_init_bif();
    erts_init_bif_chksum();
    erts_init_bif_binary();
    erts_init_bif_guard();
    erts_init_bif_persistent_term();
    erts_init_bif_re();
    erts_init_unicode();
    erts_init_external();
    erts_init_map();
    beamfile_init();
    init_db(ERTS_DB_SPNCNT_NORMAL);
    erts_init_node_tables(0);
    init_dist();
    erl_drv_thr_init();
    erts_init_async();
    erts_delay_trap = erts_export_put(am_erlang, am_delay_trap, 2);
    erts_late_init_process();
    erl_nif_init();
    assert(erts_send_info_to_logger_str_nogl("official BEAM native formatted log bridge") == 0);

    note("BEAM probe: loading signed embedded module");
    Eterm module = THE_NON_VALUE;
    for (Preload *pre = sys_preloaded(); pre->name; ++pre) { KNYTOS_LOAD_NOTE(pre);
        module = erts_atom_put((byte *)pre->name, strlen(pre->name), ERTS_ATOM_ENC_LATIN1, 1);
        Eterm result = erts_preload_module(NULL, 0, NIL, &module, pre->code, pre->size);
        assert(result == NIL);
    }
    note("BEAM probe: actual loader accepted module");
    erts_end_staging_code_ix();
    erts_commit_staging_code_ix();
    note("BEAM probe: module published");

    /* Use the upstream process constructor's empty-parent bootstrap contract.
     * The published child and whole VM remain root-owned through domain abort. */
#ifdef KNYTOS_BOOT_SYSTEM_PROCESSES
    erts_initialized = 1;
    extern Eterm erts_knytos_boot_first_process(void);
    Eterm pid = erts_knytos_boot_first_process();
#else
    Process parent;
    erts_init_empty_process(&parent);
    erts_proc_lock(&parent, ERTS_PROC_LOCK_MAIN);
    ErlSpawnOpts options;
    ERTS_SET_DEFAULT_SPAWN_OPTS(&options);
    Eterm run = erts_atom_put((byte *)"run", 3, ERTS_ATOM_ENC_LATIN1, 1);
    Eterm pid = erl_create_process(&parent, module, run, NIL, &options);
    assert(is_internal_pid(pid));
    erts_proc_unlock(&parent, ERTS_PROC_LOCK_MAIN);
    erts_cleanup_empty_process(&parent);
    erts_initialized = 1;
#endif
#ifdef KNYTOS_BOOT_SYSTEM_PROCESSES
    extern void erts_knytos_boot_system_processes(Eterm parent_pid);
    erts_knytos_boot_system_processes(pid);
#ifdef ERTS_KNYTOS_STOP_PROBE
#ifdef ERTS_KNYTOS_JOIN_PROBE
    cohort.set = erts_knytos_check_io_pollset();
    assert(cohort.set);
#endif
    stop.init = pid;
    static const char control[] = "knytos_native_stop";
    stop.message = erts_atom_put((byte *)control,sizeof(control)-1,ERTS_ATOM_ENC_LATIN1,1);
    assert(is_internal_pid(pid) && is_atom(stop.message));
#endif
#endif
#ifdef ERTS_KNYTOS_CLOCK_REACTOR
    assert(knytos_erts_clock_reactor_start(ERTS_KNYTOS_CLOCK_MAX_AGE_NS,
        ERTS_KNYTOS_CLOCK_MAX_AGE_NS/4) == KNYTOS_OK);
#endif
#ifdef ERTS_KNYTOS_BUSY_JOIN_PROBE
    busy_timer_start();
#endif
#ifdef ERTS_KNYTOS_RPC_STOP_PROBE
    assert(knytos_thread_slot_capacity() >= RPC_SLOT);
    assert(knytos_thread_start(RPC_SLOT, 1, rpc_worker, NULL) == KNYTOS_OK);
#endif
    note("BEAM probe: runnable Erlang process published; starting real ERTS cohort");
    erts_knytos_boot_dispatcher();
    erts_start_schedulers();
    abort();
}

#ifdef ERTS_KNYTOS_OTP_PROBE
static void knytos_boot_load_note(Preload *pre)
{
    struct knytos_allocation_stats stats;
    assert(knytos_allocation_stats(&stats) == KNYTOS_OK);
    char text[256];
    int length = erts_snprintf(text, sizeof(text),
        "BEAM preload %s blocks=%llu bytes=%llu peak=%llu", pre->name,
        (unsigned long long)stats.blocks, (unsigned long long)stats.requested_bytes,
        (unsigned long long)stats.peak_requested_bytes);
    assert(length > 0 && length < (int)sizeof(text));
    note(text);
}
#endif
