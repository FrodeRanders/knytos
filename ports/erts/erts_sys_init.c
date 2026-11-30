/* SPDX-License-Identifier: Apache-2.0 */
#ifdef HAVE_CONFIG_H
#include "config.h"
#endif
#include "sys.h"
#include "global.h"
#include "erts_sys_env.h"
#include "erts_sys_init.h"
#include "knytos.h"
#include <stdatomic.h>

#if !defined(__aarch64__) || defined(__FAST_MATH__)
#error "Native system initialization requires the AArch64 IEEE interpreter profile"
#endif

/* The containing startup graph stays runtime-owned after any rejection. These
 * fences never authorize replay, partial destruction or worker publication. */
static atomic_uint system_phase, float_phase;

int erts_knytos_sys_init_ready(void)
{ return atomic_load_explicit(&system_phase, memory_order_acquire) == 3; }

unsigned erts_knytos_sys_init_phase(void)
{ return knytos_thread_is_startup() ? atomic_load_explicit(&system_phase, memory_order_acquire) : UINT_MAX; }

unsigned erts_knytos_float_phase(void)
{ return knytos_thread_is_startup() ? atomic_load_explicit(&float_phase, memory_order_acquire) : UINT_MAX; }

void erts_knytos_init_float(void)
{
    if (!knytos_thread_is_startup())
        erts_thr_fatal_error(EINVAL, "initialize native floating point");
    if (atomic_load_explicit(&system_phase, memory_order_acquire) != 2
        || atomic_load_explicit(&float_phase, memory_order_acquire))
        erts_thr_fatal_error(EINVAL, "initialize native floating point");
    atomic_store_explicit(&float_phase, 1, memory_order_release);
    /* EL0 thread-local CPU state, not an owning kernel resource. The loader
     * admits FP/SIMD access and the scheduler owns preservation. Establish
     * round-to-nearest, gradual underflow, ordinary NaNs, masked exceptions
     * and clear status; no Unix signal disposition or process API is used. */
    uint64_t control, status, zero = 0;
    __asm__ __volatile__("msr fpcr, %2\n\tmsr fpsr, %2\n\tisb\n\tmrs %0, fpcr\n\tmrs %1, fpsr"
                         : "=&r"(control), "=&r"(status) : "r"(zero) : "memory");
    if (control || status)
        erts_thr_fatal_error(EIO, "verify native floating point");
    atomic_store_explicit(&float_phase, 2, memory_order_release);
}

void erl_sys_init(void)
{
    if (!knytos_thread_is_startup())
        erts_thr_fatal_error(EINVAL, "complete native system initialization");
    if (!erts_knytos_sys_args_ready() || !erts_knytos_sys_env_ready()
        || atomic_load_explicit(&system_phase, memory_order_acquire))
        erts_thr_fatal_error(EINVAL, "complete native system initialization");
    atomic_store_explicit(&system_phase, 1, memory_order_release);
    /* Picolibc's actual setvbuf locks the fixed stream. This stream already
     * delegates line buffering to the Rust console and allocates no buffer.
     * An error retains the earlier graph; it is not silently ignored. */
    if (setvbuf(stdout, NULL, _IOLBF, BUFSIZ))
        erts_thr_fatal_error(EIO, "prepare native stdout");
    atomic_store_explicit(&system_phase, 2, memory_order_release);
    erts_sys_init_float();
    if (atomic_load_explicit(&float_phase, memory_order_acquire) != 2)
        erts_thr_fatal_error(EINVAL, "complete native floating point");
    atomic_store_explicit(&system_phase, 3, memory_order_release);
}
