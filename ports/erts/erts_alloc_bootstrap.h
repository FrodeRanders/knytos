/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_ALLOC_BOOTSTRAP_H
#define KNYTOS_ERTS_ALLOC_BOOTSTRAP_H

/* Runtime-lifetime bootstrap owner. Startup thread only, once per domain.
 * It creates configuration and allocator state, not scheduler threads. */
void erts_knytos_bootstrap_allocators(void);

/* Internal common/native boundary; argv is private mutable pointer storage
 * containing the adapter's reviewed strings, retained through this call. */
int erts_knytos_early_allocator_prefix(int *argc, char **argv);
int erts_knytos_allocator_prefix_active(void);
/* Available in the errno extension; startup checks identity before this read. */
int erts_knytos_allocator_prefix_ready(void);

#endif
