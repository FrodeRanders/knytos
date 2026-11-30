/* SPDX-License-Identifier: Apache-2.0 */
#ifndef KNYTOS_ERTS_EARLY_INIT_H
#define KNYTOS_ERTS_EARLY_INIT_H

/* One guarded native early_init path. The caller owns mutable pointer slots
 * through return. Complete validation precedes canonicalization to the static
 * reviewed strings, so no runtime global borrows the caller's string storage.
 * This returns the real CPU-discovery result, including an unavailable value;
 * it does not register managed participants or boot the VM. */
int erts_knytos_early_init(int *argc, char **argv);
int erts_knytos_early_ready(void);
unsigned erts_knytos_early_phase(void);
/* Internal common check-I/O boundary: exact residual argv at phase two. */
int erts_knytos_early_io_arguments(int argc, char **argv);

struct erts_knytos_early_snapshot {
    unsigned phase;
    int cpu_discovery, after_allocator, after_io;
    int ets_moves, ets_compressed, dist_busy_limit;
    const char *program_name;
};
/* Startup-only diagnostic. The program string borrows canonical static bytes;
 * a snapshot is neither a cleanup receipt nor managed progress. */
int erts_knytos_early_snapshot(struct erts_knytos_early_snapshot *);

#endif
