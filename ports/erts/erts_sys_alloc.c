/* SPDX-License-Identifier: Apache-2.0 */
#ifdef HAVE_CONFIG_H
#include "config.h"
#endif
#include "sys.h"
#include "global.h"
#include "erl_alloc.h"

/* Native C-allocation boundary: owned by the same Rust allocation list.
 * Unlike C11 aligned_alloc, this primitive accepts an arbitrary byte count. */
extern void *knytos_aligned_alloc(size_t alignment, size_t size);

#if !defined(ERTS_KNYTOS_SYS_ALLOC) || !defined(KNYTOS_WORKER_LIBC)
#error "Native ERTS system allocation requires the selected worker-libc backend"
#endif
#if HAVE_ERTS_MSEG
#error "Native ERTS system allocation has no memory-segment backend"
#endif

_Static_assert(sizeof(Uint) == sizeof(size_t), "Native allocation sizes must match the C heap");
_Static_assert(sizeof(UWord) == sizeof(size_t), "Native alignment sizes must match the C heap");

void erts_sys_alloc_init(void)
{
    /* The C entry point already initialized the one Rust-owned allocation
     * list. No second heap, capability owner or allocator cache is created. */
}

void *erts_sys_alloc(ErtsAlcType_t type, void *extra, Uint size)
{
    (void)type; (void)extra;
    return malloc((size_t)size);
}

void *erts_sys_realloc(ErtsAlcType_t type, void *extra, void *pointer, Uint size)
{
    (void)type; (void)extra;
    return realloc(pointer, (size_t)size);
}

void erts_sys_free(ErtsAlcType_t type, void *extra, void *pointer)
{
    (void)type; (void)extra;
    free(pointer);
}

void *erts_sys_aligned_alloc(UWord alignment, UWord size)
{
    /* ERTS permits arbitrary byte counts. Retain exactly those bytes rather
     * than rounding every carrier up to an additional alignment unit. */
    if (!alignment || (alignment & (alignment - 1))) {
        errno = EINVAL;
        return NULL;
    }
    if (size > (UWord)PTRDIFF_MAX - (alignment - 1)) {
        errno = ENOMEM;
        return NULL;
    }
    void *result = knytos_aligned_alloc((size_t)alignment, (size_t)size);
    if (!result) errno = ENOMEM;
    return result;
}

void erts_sys_aligned_free(UWord alignment, void *pointer)
{
    /* The caller retains its original alignment contract. The C heap's owner
     * retains the actual layout; never reconstruct release from this scalar. */
    (void)alignment;
    free(pointer);
}

void *erts_sys_aligned_realloc(UWord alignment, void *pointer, UWord size, UWord old_size)
{
    void *replacement = erts_sys_aligned_alloc(alignment, size);
    if (!replacement) return NULL;
    if (pointer && size && old_size)
        memcpy(replacement, pointer, (size_t)(size < old_size ? size : old_size));
    erts_sys_aligned_free(alignment, pointer);
    return replacement;
}
