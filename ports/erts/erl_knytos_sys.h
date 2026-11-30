/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ERL_KNYTOS_SYS_H
#define ERL_KNYTOS_SYS_H

/* Minimal native platform surface for the complete common sys.h and clock
 * objects. Unimplemented platform operations retain their upstream declarations;
 * this header supplies no Unix descriptor, signal or CPU-accounting backend. */
#if !defined(ERTS_KNYTOS) || !defined(ERTS_KNYTOS_CLOCK) || !defined(ETHR_KNYTOS)
#error "The native Knytos sys header requires native platform, clock and ethread selection"
#endif
#if defined(UNIX) || defined(__WIN32__) || defined(ETHR_PTHREADS) || defined(ETHR_WIN32_THREADS)
#error "The native Knytos sys header cannot select another platform"
#endif
#ifdef KNYTOS_ERTS_TIME_CONTRACT_PROBE
#error "The native Knytos sys header requires the complete common time record"
#endif
#if !defined(KNYTOS_NATIVE_WORKERS) || !defined(KNYTOS_WORKER_LIBC) || !defined(KNYTOS_SERVICE_WORKER)
#error "The native Knytos sys header requires the service-worker C profile"
#endif
#if defined(WANT_NONBLOCKING) && !defined(ERTS_KNYTOS_CHECK_IO)
#error "Native Knytos descriptor readiness is not implemented"
#endif

#include <stdio.h>
#include <math.h>
#include <limits.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "erl_errno.h"
#include "erts_clock_platform.h"

#ifdef ERTS_KNYTOS_CHECK_IO
/* Non-contiguous, nonreused source identities from the native owning pollset.
 * These are observation tokens, never kernel capabilities or Unix FDs. */
#if defined(ERTS_SYS_CONTINOUS_FD_NUMBERS) || defined(ERTS_USE_POLL) || defined(ERTS_ENABLE_KERNEL_POLL)
#error "Native source tokens cannot select descriptor backends"
#endif
#define ERTS_SYS_FD_TYPE uint64_t
#define ERTS_SYS_FD_INVALID UINT64_MAX
#endif

/* The initial headless profile permits upstream's +A0 path. Common
 * erts_init_async creates no async pool at zero; positive pool sizes still
 * require independent native thread-capacity and driver qualification. */
#define ERTS_MIN_NO_OF_ASYNC_THREADS 0

/* Explicitly selected and linked native system allocator, including genuine
 * aligned allocation through the C heap. No mmap/mseg support is implied. */
#ifdef ERTS_KNYTOS_SYS_ALLOC
#define ERTS_HAVE_ERTS_SYS_ALIGNED_ALLOC 1
#endif

#ifdef ERTS_KNYTOS_UTILS
/* Follow upstream's value-based IEEE error policy. The exception-context
 * argument is intentionally unused: errors come from the actual nonfinite
 * result, rather than a Unix signal or process exception flag. Native system
 * initialization separately establishes masked IEEE controls. */
#define erts_isfinite isfinite
#define __ERTS_FP_CHECK_INIT(fpexnp) do {} while (0)
#define __ERTS_FP_ERROR(fpexnp, f, Action) if (!erts_isfinite(f)) { Action; } else {}
#define __ERTS_FP_ERROR_THOROUGH(fpexnp, f, Action) __ERTS_FP_ERROR(fpexnp, f, Action)
#define ERTS_FP_CHECK_INIT(p) __ERTS_FP_CHECK_INIT(&(p)->fp_exception)
#define ERTS_FP_ERROR(p, f, Action) __ERTS_FP_ERROR(&(p)->fp_exception, f, Action)
#define ERTS_FP_ERROR_THOROUGH(p, f, Action) __ERTS_FP_ERROR_THOROUGH(&(p)->fp_exception, f, Action)
#endif

/* Only the common timer's remaining-duration record. This grants no POSIX
 * time API and does not provide erts_time_remaining or timer delivery. */
typedef struct {
    long tv_sec;
    long tv_usec;
} SysTimeval;

#endif
