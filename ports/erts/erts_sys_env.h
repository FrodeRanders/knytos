/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_SYS_ENV_H
#define KNYTOS_ERTS_SYS_ENV_H

/* Native byte environment: case-sensitive keys without NUL/'=', non-NUL
 * values, caller-owned local trees or the locked runtime-lifetime global tree.
 * These are storage bounds, never launch authority or process configuration. */
enum { ERTS_KNYTOS_ENV_KEY_LIMIT = 256, ERTS_KNYTOS_ENV_VALUE_LIMIT = 4096,
       ERTS_KNYTOS_ENV_ENTRY_LIMIT = 128, ERTS_KNYTOS_ENV_BYTE_LIMIT = 65536 };
void erts_sys_env_init(void);
int erts_knytos_sys_env_ready(void);
int erts_knytos_sys_args_ready(void);
unsigned erts_knytos_sys_env_phase(void);
/* Actual global fallible allocator, also the preparation-injection boundary. */
void *erts_knytos_env_alloc(Uint size);

#endif
