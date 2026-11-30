/* SPDX-License-Identifier: Apache-2.0 */
#pragma STDC FENV_ACCESS ON
#include <assert.h>
#include <errno.h>
#include <float.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "knytos.h"
#include "config.h"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
#include "sys.h"
#include "global.h"
#include "erl_osenv.h"
#include "erts_alloc_bootstrap.h"
#include "erts_poll_native.h"
#include "erts_progress_native.h"
#include "erts_late_startup.h"
#include "erts_sys_env.h"
#include "erts_sys_init.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_extensions.h"

#ifndef CASE
#define CASE 249
#endif

static int armed;
static uint64_t retained_bytes, retained_blocks;
static const uint64_t dirty_control = (UINT64_C(1) << 22) | (UINT64_C(1) << 24) | (UINT64_C(1) << 25);
static const uint64_t dirty_status = 3;
static char argument[] = "retained platform callback";
static ethr_ts_event *peer;
static ethr_event ready;
static struct input {
    unsigned id, iterations;
    ethr_event turn, acknowledgement;
} inputs[2];

static uint64_t control(void)
{ uint64_t value; __asm__ __volatile__("mrs %0, fpcr" : "=r"(value)); return value; }
static uint64_t status(void)
{ uint64_t value; __asm__ __volatile__("mrs %0, fpsr" : "=r"(value)); return value; }
static void set_float(uint64_t cr, uint64_t sr)
{
    __asm__ __volatile__("msr fpcr, %0\n\tmsr fpsr, %1\n\tisb" : : "r"(cr), "r"(sr) : "memory");
}
static void capture(void)
{
    struct knytos_allocation_stats s;
    assert(knytos_allocation_stats(&s) == KNYTOS_OK);
    retained_bytes = s.requested_bytes; retained_blocks = s.blocks;
}

int __real_setvbuf(FILE *, char *, int, size_t);
int __wrap_setvbuf(FILE *, char *, int, size_t);
void __real_erts_knytos_init_float(void);
void __wrap_erts_knytos_init_float(void);
_Noreturn void __real_abort(void);
_Noreturn void __wrap_abort(void);

int __wrap_setvbuf(FILE *stream, char *buffer, int mode, size_t size)
{
    if (armed && CASE == 252) { errno = EIO; return -1; }
    return __real_setvbuf(stream, buffer, mode, size);
}
void __wrap_erts_knytos_init_float(void)
{
    if (armed && CASE == 253)
        erts_thr_fatal_error(EIO, "inject native float preparation rejection");
    __real_erts_knytos_init_float();
}
_Noreturn void __wrap_abort(void)
{
    static int observing;
    if (observing++ || CASE == 249) __real_abort();
    struct knytos_allocation_stats s;
    assert(knytos_allocation_stats(&s) == KNYTOS_OK);
    assert(s.requested_bytes == retained_bytes && s.blocks == retained_blocks);
    assert(control() == dirty_control && status() == dirty_status);
    if (CASE == 251) {
        assert(!knytos_thread_is_startup() && peer && (peer->iflgs & ETHR_TS_EV_BUSY));
        assert(!strcmp(argument, "retained platform callback"));
        assert(erts_knytos_sys_init_ready() && erts_knytos_sys_args_ready());
        assert(erts_knytos_sys_init_phase() == UINT_MAX);
    } else {
        assert(knytos_thread_is_startup());
        unsigned expected = CASE == 250 ? 3 : CASE == 252 ? 1 : CASE == 253 ? 2 : 0;
        assert(erts_knytos_sys_init_phase() == expected && (erts_knytos_sys_init_ready() != 0) == (CASE == 250));
        assert(erts_knytos_float_phase() == (CASE == 250 ? 2u : 0u));
        if (CASE != 254) assert(erts_knytos_sys_args_ready() && erts_knytos_sys_env_ready());
    }
    static const char text[] = "ERTS SYS INIT terminal rejection retains complete startup owners and FP state PASS\n";
    knytos_console_write(text, sizeof(text)-1);
    __real_abort();
}
static void finalizer(void)
{
    static const char text[] = "ERTS SYS INIT unexpected finalizer\n";
    knytos_console_write(text, sizeof(text)-1);
}

static uint64_t bits(double value)
{ uint64_t result; memcpy(&result, &value, sizeof(result)); return result; }
static void conversions(void)
{
    double values[] = {0.0, -0.0, 1.5, -2.75, DBL_MIN, 0x1p-1074, DBL_MAX};
    for (unsigned i = 0; i < sizeof(values)/sizeof(values[0]); ++i) {
        char buffer[128]; double parsed = 7;
        int length = sys_double_to_chars_ext(values[i], buffer, sizeof(buffer), 17);
        assert(length > 0 && length == (int)strlen(buffer));
        assert(sys_chars_to_double(buffer, &parsed) == 0 && bits(parsed) == bits(values[i]));
    }
    char comma[] = "1,5"; double parsed;
    assert(sys_chars_to_double(comma, &parsed) == 0 && parsed == 1.5);
    char *invalid[] = {"1", "1.", ".5", " 1.0", "1.0x", "nan", "inf", "1.0e999"};
    for (unsigned i = 0; i < sizeof(invalid)/sizeof(invalid[0]); ++i) {
        char buffer[32]; strcpy(buffer, invalid[i]);
        assert(sys_chars_to_double(buffer, &parsed) == -1);
    }
    char tiny[] = "1.0e-999";
    assert(sys_chars_to_double(tiny, &parsed) == 0 && parsed == 0 && !errno);
    char buffer[3]; assert(sys_double_to_chars_ext(1.5, buffer, sizeof(buffer), 17) == -1);
    char unchanged[] = "retained";
    assert(sys_double_to_chars_ext(1.5, unchanged, sizeof(unchanged), SIZE_MAX) == -1);
    assert(sys_double_to_chars_ext(1.5, unchanged, sizeof(unchanged), (size_t)INT_MAX + 1) == -1);
    assert(sys_double_to_chars_ext(1.5, unchanged, sizeof(unchanged), sizeof(unchanged)) == -1);
    assert(!strcmp(unchanged, "retained"));
    unsigned errors = 0;
    ERTS_FP_CHECK_INIT((Process *)NULL);
    ERTS_FP_ERROR((Process *)NULL, 1.5, ++errors);
    ERTS_FP_ERROR((Process *)NULL, INFINITY, ++errors);
    ERTS_FP_ERROR_THOROUGH((Process *)NULL, NAN, ++errors);
    assert(errors == 2);
    /* Numeric conversions may set ordinary IEEE status. Start the isolation
     * check with a known local environment, without replaying global init. */
    set_float(0, 0);
}

static void *worker(void *argument_pointer)
{
    assert(control() == 0 && status() == 0 && erts_knytos_sys_init_ready());
    if (CASE == 251) {
        assert(argument_pointer == argument);
        peer = ethr_get_ts_event();
        set_float(dirty_control, dirty_status); capture(); ethr_event_set(&ready);
        erl_sys_init(); __real_abort();
    }
    struct input *input = argument_pointer;
    uint64_t cr = (uint64_t)(input->id + 1) << 22, sr = UINT64_C(1) << input->id;
    set_float(cr, sr);
    for (unsigned n = 0; n < 32; ++n) {
        assert(ethr_event_wait(&input->turn) == 0);
        ethr_event_reset(&input->turn);
        assert(control() == cr && status() == sr);
        volatile double a = 1.0, b = 0x1p-53;
        double sum = a + b;
        assert(bits(sum) == bits(input->id ? 1.0 : 0x1.0000000000001p0));
        assert(control() == cr && (status() & sr) == sr);
        set_float(cr, sr);
        ++input->iterations;
        ethr_event_set(&input->acknowledgement);
    }
    set_float(0, 0);
    return input;
}

int main(void)
{
    if (CASE != 249) assert(atexit(finalizer) == 0);
    erts_knytos_bootstrap_allocators(); erts_knytos_init_check_io();
    erts_knytos_init_progress(); erts_knytos_late_startup();
    int argc = 1; char *argv[] = {"beam.knytos", NULL};
    if (CASE != 254) erl_sys_args(&argc, argv);
    capture(); armed = 1; set_float(dirty_control, dirty_status);
    if (CASE == 255) {erts_sys_init_float(); __real_abort();}
    erl_sys_init();
    assert(erts_knytos_sys_init_ready() && erts_knytos_sys_init_phase() == 3 && erts_knytos_float_phase() == 2);
    assert(!control() && !status() && argc == 1 && !argv[1]);
    struct knytos_allocation_stats prepared;
    assert(knytos_allocation_stats(&prepared) == KNYTOS_OK);
    assert(prepared.requested_bytes == retained_bytes && prepared.blocks == retained_blocks);
    if (CASE == 250) {set_float(dirty_control, dirty_status); capture(); erl_sys_init(); __real_abort();}
    armed = 0;
    if (CASE == 251) {
        assert(ethr_event_init(&ready) == 0);
        ethr_tid tid; assert(ethr_thr_create(&tid, worker, argument, NULL) == 0);
        assert(ethr_event_wait(&ready) == 0); ethr_thr_join(tid, NULL); __real_abort();
    }
    conversions();
    ethr_tid tids[2];
    for (unsigned i = 0; i < 2; ++i) {
        inputs[i].id = i;
        assert(ethr_event_init(&inputs[i].turn) == 0 && ethr_event_init(&inputs[i].acknowledgement) == 0);
        assert(ethr_thr_create(&tids[i], worker, &inputs[i], NULL) == 0);
    }
    for (unsigned n = 0; n < 32; ++n) for (unsigned i = 0; i < 2; ++i) {
        ethr_event_reset(&inputs[i].acknowledgement);
        ethr_event_set(&inputs[i].turn);
        assert(ethr_event_wait(&inputs[i].acknowledgement) == 0);
        assert(!control() && !status());
    }
    for (unsigned i = 0; i < 2; ++i) {
        void *result; assert(ethr_thr_join(tids[i], &result) == 0 && result == &inputs[i]);
        assert(inputs[i].iterations == 32);
        assert(ethr_event_destroy(&inputs[i].turn) == 0 && ethr_event_destroy(&inputs[i].acknowledgement) == 0);
    }
    assert(erts_fprintf(stdout, "ERTS SYS INIT fixed headless streams and IEEE controls PASS\n") > 0 && fflush(stdout) == 0);
    erts_osenv_t *environment = erts_sys_rwlock_global_osenv(); erts_osenv_clear(environment);
    erts_sys_rwunlock_global_osenv();
    assert(knytos_ethr_threads_shutdown() == 0 && knytos_ethr_ts_events_clear() == 0);
    assert(erts_knytos_poll_close(erts_knytos_check_io_pollset()) == 0);
    static const char text[] = "ERTS SYS INIT real float conversion isolated FP controls and status across worker waits exact joins PASS";
    uint32_t truncated = 99;
    assert(knytos_log_event(KNYTOS_LOG_EVENT_INFO, "erts.startup.platform", 21, text, sizeof(text)-1, &truncated) == KNYTOS_OK && !truncated);
    return 0;
}
