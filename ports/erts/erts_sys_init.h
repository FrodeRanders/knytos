/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_SYS_INIT_H
#define KNYTOS_ERTS_SYS_INIT_H

/* Startup-only, once, after native system arguments and environment. Readiness
 * covers fixed headless streams and local IEEE FP controls, not managed
 * schedulers, time supervision, drivers or a complete emulator. */
int erts_knytos_sys_init_ready(void);
unsigned erts_knytos_sys_init_phase(void);
unsigned erts_knytos_float_phase(void);
void erts_knytos_init_float(void);

#endif
