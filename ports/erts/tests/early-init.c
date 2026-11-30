/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "knytos.h"
#include "config.h"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
/* Upstream inline HAlloc compares its signed heap delta with Uint. */
#pragma GCC diagnostic ignored "-Wsign-compare"
#include "sys.h"
#include "global.h"
#include "erl_db.h"
#include "dist.h"
#include "erl_thr_progress.h"
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_poll_native.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#include "erts_sys_env.h"
#include "erts_sys_init.h"
#include "erts_early_init.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 256
#endif

/* One owning experiment retains caller storage, the pollset borrow/source and
 * worker gates/payload through observation and exact join, or terminal abort.
 * No numeric token here owns a kernel capability: the pollset owns its timer. */
static struct {
    int argc, saved_argc, armed;
    unsigned count, io_calls, args_calls;
    char *argv[ERTS_KNYTOS_ARGUMENT_CAPACITY + 1];
    char *saved_argv[ERTS_KNYTOS_ARGUMENT_CAPACITY + 1];
    char strings[ERTS_KNYTOS_ARGUMENT_CAPACITY][128];
    struct knytos_allocation_stats retained;
    struct erts_knytos_early_snapshot early;
    struct erts_knytos_progress_snapshot progress;
    ErtsPollSet *set;
    ErtsSysFdType timer;
    ethr_event ready;
    ethr_tid worker;
    ethr_ts_event *peer;
    char payload[32];
} experiment;

static void request(void)
{
    const char *const *profile = erts_knytos_early_profile(&experiment.count);
    assert(experiment.count <= ERTS_KNYTOS_ARGUMENT_CAPACITY && !profile[experiment.count]);
    experiment.argc = (int)experiment.count;
    memset(experiment.argv, 0, sizeof(experiment.argv));
    for (unsigned i = 0; i < experiment.count; ++i) {
        assert(strlen(profile[i]) < sizeof(experiment.strings[i]));
        strcpy(experiment.strings[i], profile[i]);
        experiment.argv[i] = experiment.strings[i];
    }
}
static void dirty_defaults(void)
{
    erts_ets_realloc_always_moves = true;
    erts_ets_always_compress = true;
    erts_dist_buf_busy_limit = -1;
}
static void pending_timer(void)
{
    experiment.set = erts_knytos_check_io_pollset();
    assert(experiment.set && erts_knytos_poll_timer(experiment.set, 60000, &experiment.timer) == 0);
}
static void capture(void)
{
    assert(knytos_allocation_stats(&experiment.retained) == KNYTOS_OK);
    experiment.saved_argc = experiment.argc;
    memcpy(experiment.saved_argv, experiment.argv, sizeof(experiment.argv));
    if (knytos_thread_is_startup()) {
        assert(erts_knytos_early_snapshot(&experiment.early) == 0);
        assert(erts_knytos_progress_snapshot(&experiment.progress) == 0);
    }
}
static void environment(void)
{
    const erts_osenv_t *env = erts_sys_rlock_global_osenv();
    char buffer[32];
    erts_osenv_data_t key = {11, "EARLY_LABEL"}, value = {sizeof(buffer), buffer};
    assert(erts_osenv_get_native(env, &key, &value) == 1);
    assert(value.length == 10 && !memcmp(buffer, "integrated", 10));
    erts_sys_runlock_global_osenv();
}

void __real_erts_init_check_io(int *, char **);
void __wrap_erts_init_check_io(int *, char **);
void __real_erts_thr_progress_init(int, int, int);
void __wrap_erts_thr_progress_init(int, int, int);
int __real_ethr_late_init(ethr_late_init_data *);
int __wrap_ethr_late_init(ethr_late_init_data *);
void __real_erl_sys_args(int *, char **);
void __wrap_erl_sys_args(int *, char **);
void __real_erl_sys_init(void);
void __wrap_erl_sys_init(void);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);

void __wrap_erts_init_check_io(int *argc, char **argv)
{
    assert(argc == &experiment.argc && argv == experiment.argv && *argc == 11 && !argv[11]);
    assert(erts_knytos_early_phase() == 2 && erts_knytos_allocator_prefix_ready());
    ++experiment.io_calls;
    if (experiment.armed && CASE == 261) {
        capture(); erts_thr_fatal_error(EIO, "inject integrated check I/O boundary rejection");
    }
    __real_erts_init_check_io(argc, argv);
}
void __wrap_erts_thr_progress_init(int schedulers, int managed, int unmanaged)
{
    assert(schedulers == 1 && managed == 4 && unmanaged == 2);
    assert(erts_knytos_early_phase() == 3 && erts_knytos_check_io_ready() && experiment.argc == 5);
    if (experiment.armed && CASE == 262) {
        pending_timer(); capture(); erts_thr_fatal_error(EIO, "inject integrated progress boundary rejection");
    }
    __real_erts_thr_progress_init(schedulers, managed, unmanaged);
}
int __wrap_ethr_late_init(ethr_late_init_data *data)
{
    if (experiment.armed && CASE == 263) {
        assert(erts_knytos_early_phase() == 4 && erts_knytos_progress_ready() && erts_knytos_queue_phase() == 2);
        pending_timer(); capture(); erts_thr_fatal_error(EIO, "inject integrated ethread late boundary rejection");
    }
    return __real_ethr_late_init(data);
}
void __wrap_erl_sys_args(int *argc, char **argv)
{
    assert(argc == &experiment.argc && argv == experiment.argv && *argc == 5 && !argv[5]);
    assert(erts_knytos_early_phase() == 5);
    ++experiment.args_calls;
    __real_erl_sys_args(argc, argv);
}
void __wrap_erl_sys_init(void)
{
    assert(erts_knytos_early_phase() == 6 && erts_knytos_sys_args_ready());
    if (experiment.armed && CASE == 264) {
        environment(); pending_timer(); capture();
        erts_thr_fatal_error(EIO, "inject integrated platform boundary rejection");
    }
    __real_erl_sys_init();
}
_Noreturn void __wrap_abort(void)
{
    static int observing;
    if (observing++ || CASE == 256) __real_abort();
    struct knytos_allocation_stats current;
    assert(knytos_allocation_stats(&current) == KNYTOS_OK);
    assert(current.requested_bytes == experiment.retained.requested_bytes && current.blocks == experiment.retained.blocks);
    assert(experiment.argc == experiment.saved_argc && !memcmp(experiment.argv, experiment.saved_argv, sizeof(experiment.argv)));
    if (CASE == 258) {
        assert(!knytos_thread_is_startup() && erts_knytos_early_phase() == UINT_MAX && erts_knytos_early_ready());
        assert(experiment.peer && (experiment.peer->iflgs & ETHR_TS_EV_BUSY));
        assert(!strcmp(experiment.payload, "retained integrated worker"));
    } else {
        struct erts_knytos_early_snapshot early;
        struct erts_knytos_progress_snapshot progress;
        assert(erts_knytos_early_snapshot(&early) == 0 && !memcmp(&early, &experiment.early, sizeof(early)));
        assert(erts_knytos_progress_snapshot(&progress) == 0 && !memcmp(&progress, &experiment.progress, sizeof(progress)));
        unsigned phase = CASE == 257 ? 7 : CASE == 261 ? 2 : CASE == 262 ? 3 : CASE == 263 ? 4 : CASE == 264 ? 6 : 0;
        assert(early.phase == phase && early.ets_moves && early.ets_compressed && early.dist_busy_limit == -1);
        assert((erts_knytos_early_ready() != 0) == (CASE == 257));
        if (CASE == 265) assert(erts_knytos_allocator_prefix_ready());
        if (CASE == 264) environment();
    }
    if (experiment.set) {
        struct knytos_poll_result result;
        assert(erts_knytos_poll_result(experiment.set, experiment.timer, &result) == EAGAIN);
    }
    static const char text[] = "ERTS EARLY INIT terminal rejection retains same arguments complete accepted prefix and original backing PASS\n";
    knytos_console_write(text, sizeof(text)-1);
    __real_abort();
}
static void finalizer(void)
{
    static const char text[] = "ERTS EARLY INIT unexpected finalizer\n";
    knytos_console_write(text, sizeof(text)-1);
}
static void *worker(void *payload)
{
    assert(payload == experiment.payload && erts_knytos_early_ready());
    assert(erts_knytos_sys_args_ready() && erts_knytos_sys_init_ready());
    assert(!erts_thr_progress_data() && !erts_thr_progress_is_managed_thread());
    if (CASE == 258) {
        request(); experiment.peer = ethr_get_ts_event(); capture();
        ethr_event_set(&experiment.ready);
        (void)erts_knytos_early_init(&experiment.argc, experiment.argv); __real_abort();
    }
    environment();
    ErtsThrPrgrDelayHandle handle = erts_thr_progress_unmanaged_delay();
    erts_thr_progress_unmanaged_continue(handle);
    assert(!erts_thr_progress_data());
    return payload;
}

int main(void)
{
    request(); dirty_defaults();
    if (CASE != 256) assert(atexit(finalizer) == 0);
    if (CASE == 259) strcpy(experiment.strings[experiment.count - 3], "2");
    if (CASE == 260) experiment.argc = ERTS_KNYTOS_ARGUMENT_CAPACITY + 1;
    if (CASE == 265) erts_knytos_bootstrap_allocators();
    capture(); experiment.armed = 1;
    int configured = erts_knytos_early_init(&experiment.argc, experiment.argv);
    assert(CASE == 256 || CASE == 257 || CASE == 258);
    assert(erts_knytos_early_snapshot(&experiment.early) == 0 && experiment.early.phase == 7);
    assert(configured == -ENOTSUP && configured == experiment.early.cpu_discovery);
    struct erts_knytos_late_snapshot late;
    assert(erts_knytos_late_snapshot(&late) == 0 && late.cpu_configured == configured);
    assert(experiment.early.after_allocator == 11 && experiment.early.after_io == 5 && experiment.argc == 5);
    assert(!experiment.early.ets_moves && !experiment.early.ets_compressed && experiment.early.dist_busy_limit == ERTS_DE_BUSY_LIMIT);
    assert(experiment.io_calls == 1 && experiment.args_calls == 1);
    const char *const *profile = erts_knytos_early_profile(NULL);
    for (unsigned i = 0; i < 5; ++i) assert(experiment.argv[i] == profile[i]);
    for (unsigned i = 5; i <= experiment.count; ++i) assert(!experiment.argv[i]);
    memset(experiment.strings, 'x', sizeof(experiment.strings));
    assert(experiment.early.program_name == profile[0] && !strcmp(experiment.early.program_name, "beam.knytos"));
    assert(erts_knytos_allocator_prefix_ready() && erts_knytos_check_io_ready() && erts_knytos_progress_ready());
    assert(erts_knytos_late_startup_ready() && erts_knytos_sys_args_ready() && erts_knytos_sys_init_ready());
    assert(erts_knytos_progress_snapshot(&experiment.progress) == 0);
    assert(experiment.progress.managed_slots == 4 && experiment.progress.unmanaged_slots == 2);
    assert(!experiment.progress.managed_registered && !experiment.progress.unmanaged_registered);
    assert(!experiment.progress.unmanaged_refs[0] && !experiment.progress.unmanaged_refs[1]);
    if (CASE == 257) {
        dirty_defaults(); pending_timer(); capture();
        (void)erts_knytos_early_init(&experiment.argc, experiment.argv); __real_abort();
    }
    experiment.armed = 0;
    if (CASE == 256) {
        experiment.set = erts_knytos_check_io_pollset();
        assert(erts_knytos_poll_timer(experiment.set, 1, &experiment.timer) == 0);
        int wake = 1;
        assert(erts_poll_control(experiment.set, experiment.timer, ERTS_POLL_OP_ADD, ERTS_POLL_EV_IN, &wake) == ERTS_POLL_EV_IN && !wake);
        ErtsPollResFd event; int length = 1;
        assert(erts_poll_wait(experiment.set, &event, &length, NULL, ERTS_POLL_INF_TIMEOUT) == 0 && length == 1);
        assert(ERTS_POLL_RES_GET_FD(&event) == experiment.timer && ERTS_POLL_RES_GET_EVTS(&event) == ERTS_POLL_EV_IN);
        struct knytos_poll_result result;
        assert(erts_knytos_poll_result(experiment.set, experiment.timer, &result) == 0 && result.status == KNYTOS_OK);
        assert(erts_poll_control(experiment.set, experiment.timer, ERTS_POLL_OP_DEL, 0, &wake) == 0 && !wake);
        assert(erts_knytos_poll_source_close(experiment.set, experiment.timer) == 0);
    }
    strcpy(experiment.payload, "retained integrated worker");
    assert(ethr_event_init(&experiment.ready) == 0);
    assert(ethr_thr_create(&experiment.worker, worker, experiment.payload, NULL) == 0);
    if (CASE == 258) assert(ethr_event_wait(&experiment.ready) == 0);
    void *returned;
    assert(ethr_thr_join(experiment.worker, &returned) == 0 && returned == experiment.payload);
    assert(CASE == 256 && ethr_event_destroy(&experiment.ready) == 0);
    struct erts_knytos_progress_snapshot after;
    assert(erts_knytos_progress_snapshot(&after) == 0 && !memcmp(&after, &experiment.progress, sizeof(after)));
    erts_osenv_t *env = erts_sys_rwlock_global_osenv(); erts_osenv_clear(env);
    erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    assert(erts_knytos_poll_close(experiment.set) == 0);
    static const char text[] = "ERTS EARLY INIT integrated native startup shared arguments canonical lifetime real timer environment worker exact join PASS";
    uint32_t truncated = 99;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO, "erts.startup.early", 18, text, sizeof(text)-1, &truncated) == KNYTOS_OK && !truncated);
    return 0;
}
