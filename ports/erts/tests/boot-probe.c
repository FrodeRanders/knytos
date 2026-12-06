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

int main(void)
{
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
#endif
#ifdef ERTS_KNYTOS_CLOCK_REACTOR
    assert(knytos_erts_clock_reactor_start(ERTS_KNYTOS_CLOCK_MAX_AGE_NS,
        ERTS_KNYTOS_CLOCK_MAX_AGE_NS/4) == KNYTOS_OK);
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
