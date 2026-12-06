/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_SMP_PROBE_H
#define KNYTOS_ERTS_SMP_PROBE_H
/* Include after the caller's ethread interface. The OTP and standalone
 * interfaces define the same qualified native layout in separate headers. */
#include <stdint.h>

/* Experimental two-LP scheduler publication through the ordinary ethread
 * owner. Startup is the sole creator; success retains all input borrows until
 * exact join or whole-domain retirement. This supplies no retirement proof. */
int knytos_smp_thr_create(ethr_tid *, void *(*)(void *), void *, ethr_thr_opts *, uint32_t);
#endif
