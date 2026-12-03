/*
 * %CopyrightBegin%
 *
 * SPDX-License-Identifier: Apache-2.0
 * 
 * Copyright Ericsson AB 2017-2025. All Rights Reserved.
 * 
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 * 
 * %CopyrightEnd%
 */

#ifdef HAVE_CONFIG_H
#  include "config.h"
#endif

#include "sys.h"
#include "global.h"

#include "bif.h"

#include "erl_bits.h"
#include "erl_io_queue.h"
#include <limits.h>

static void free_binary(ErtsIOQBinary *b, int driver);
static ErtsIOQBinary *alloc_binary(Uint size, char *source, void **iov_base, int driver);

void erts_ioq_init(ErtsIOQueue *q, ErtsAlcType_t alct, int driver)
{

    ERTS_CT_ASSERT(offsetof(ErlNifIOVec,flags) == sizeof(ErtsIOVecCommon));
    ERTS_CT_ASSERT(sizeof(ErlIOVec) == sizeof(ErtsIOVecCommon));
    ERTS_CT_ASSERT(sizeof(size_t) == sizeof(ErlDrvSizeT));
    ERTS_CT_ASSERT(sizeof(size_t) == sizeof(Uint));

    q->alct = alct;
    q->driver = driver;
    q->size = 0;
    q->v_head = q->v_tail = q->v_start = q->v_small;
    q->v_end = q->v_small + ERTS_SMALL_IO_QUEUE;
    q->b_head = q->b_tail = q->b_start = q->b_small;
    q->b_end = q->b_small + ERTS_SMALL_IO_QUEUE;
}

void erts_ioq_clear(ErtsIOQueue *q)
{
    ErtsIOQBinary** binp = q->b_head;
    int driver = q->driver;

    if (q->v_start != q->v_small)
	erts_free(q->alct, (void *) q->v_start);

    while(binp < q->b_tail) {
	if (*binp != NULL)
            free_binary(*binp, driver);
	binp++;
    }
    if (q->b_start != q->b_small)
	erts_free(q->alct, (void *) q->b_start);
    q->v_start = q->v_end = q->v_head = q->v_tail = NULL;
    q->b_start = q->b_end = q->b_head = q->b_tail = NULL;
    q->size = 0;
}

static void free_binary(ErtsIOQBinary *b, int driver)
{
    if (driver)
        driver_free_binary(&b->driver);
    else if (erts_refc_dectest(&b->nif.intern.refc, 0) == 0)
        erts_bin_free(&b->nif);
}

static ErtsIOQBinary *alloc_binary(Uint size, char *source, void **iov_base, int driver)
{
    if (driver) {
        ErlDrvBinary *bin = driver_alloc_binary(size);
        if (!bin) return NULL;
        sys_memcpy(bin->orig_bytes, source, size);
        *iov_base = bin->orig_bytes;
        return (ErtsIOQBinary *)bin;
    } else {
        /* This clause can be triggered in enif_ioq_enq_binary is used */
        Binary *bin = erts_bin_nrml_alloc_fnf(size);
        if (!bin) return NULL;
        erts_refc_init(&bin->intern.refc, 1);
        sys_memcpy(bin->orig_bytes, source, size);
        *iov_base = bin->orig_bytes;
        return (ErtsIOQBinary *)bin;
    }
}

Uint erts_ioq_size(const ErtsIOQueue *q)
{
    return q->size;
}

/* One preparation owns every new binary until queue publication. Existing
 * input binary references and vector storage remain borrowed and unchanged. */
typedef struct {
    SysIOVec iov;
    ErtsIOQBinary *binary;
    int owned;
} PreparedIOQueueElement;

typedef struct {
    PreparedIOQueueElement *elements;
    PreparedIOQueueElement small[ERTS_SMALL_IO_QUEUE];
    SysIOVec *queue_iov;
    ErtsIOQBinary **queue_bins;
    ErtsAlcType_t alct;
    int driver, count;
    Uint size;
} PreparedIOQueue;

static void release_prepared(PreparedIOQueue *prepared)
{
    if (prepared->elements) {
        for (int i=0; i<prepared->count; ++i)
            if (prepared->elements[i].owned)
                free_binary(prepared->elements[i].binary, prepared->driver);
        if (prepared->elements != prepared->small)
            erts_free(prepared->alct, prepared->elements);
        prepared->elements = NULL;
    }
    if (prepared->queue_iov) erts_free(prepared->alct, prepared->queue_iov);
    if (prepared->queue_bins) erts_free(prepared->alct, prepared->queue_bins);
    prepared->queue_iov = NULL;
    prepared->queue_bins = NULL;
}

/* expand queue to hold n elements in tail or head */
static int expandq(ErtsIOQueue *q, int n, int tail, PreparedIOQueue *prepared)
/* tail: 0 if make room in head, make room in tail otherwise */
{
    int h_sz;  /* room before header */
    int t_sz;  /* room after tail */
    int q_sz;  /* occupied */
    int nvsz;
    SysIOVec* niov;
    ErtsIOQBinary** nbinv;

    h_sz = q->v_head - q->v_start;
    t_sz = q->v_end -  q->v_tail;
    q_sz = q->v_tail - q->v_head;

    if (tail && (n <= t_sz)) /* do we need to expand tail? */
	return 0;
    else if (!tail && (n <= h_sz))  /* do we need to expand head? */
	return 0;
    else if (n > (h_sz + t_sz)) { /* need to allocate */
	/* we may get little extra but it ok */
	if (q->v_end - q->v_start > INT_MAX - n)
            return -1;
        nvsz = (int)(q->v_end - q->v_start) + n;
        if ((Uint)nvsz > ((Uint)-1) / sizeof(SysIOVec)
            || (Uint)nvsz > ((Uint)-1) / sizeof(ErtsIOQBinary*)) return -1;

	niov = prepared->queue_iov = erts_alloc_fnf(q->alct, nvsz * sizeof(SysIOVec));
	if (!niov)
	    return -1;
	nbinv = prepared->queue_bins = erts_alloc_fnf(q->alct, nvsz * sizeof(ErtsIOQBinary*));
	if (!nbinv) return -1;
	if (tail) {
	    sys_memcpy(niov, q->v_head, q_sz*sizeof(SysIOVec));
	    if (q->v_start != q->v_small)
		erts_free(q->alct, (void *) q->v_start);
	    q->v_start = niov;
	    q->v_end = niov + nvsz;
	    q->v_head = q->v_start;
	    q->v_tail = q->v_head + q_sz;

	    sys_memcpy(nbinv, q->b_head, q_sz*sizeof(ErtsIOQBinary*));
	    if (q->b_start != q->b_small)
		erts_free(q->alct, (void *) q->b_start);
	    q->b_start = nbinv;
	    q->b_end = nbinv + nvsz;
	    q->b_head = q->b_start;
	    q->b_tail = q->b_head + q_sz;
	}
	else {
	    sys_memcpy(niov+nvsz-q_sz, q->v_head, q_sz*sizeof(SysIOVec));
	    if (q->v_start != q->v_small)
		erts_free(q->alct, (void *) q->v_start);
	    q->v_start = niov;
	    q->v_end = niov + nvsz;
	    q->v_tail = q->v_end;
	    q->v_head = q->v_tail - q_sz;

	    sys_memcpy(nbinv+nvsz-q_sz, q->b_head, q_sz*sizeof(ErtsIOQBinary*));
	    if (q->b_start != q->b_small)
		erts_free(q->alct, (void *) q->b_start);
	    q->b_start = nbinv;
	    q->b_end = nbinv + nvsz;
	    q->b_tail = q->b_end;
	    q->b_head = q->b_tail - q_sz;
	}
    }
    else if (tail) {  /* move to beginning to make room in tail */
	sys_memmove(q->v_start, q->v_head, q_sz*sizeof(SysIOVec));
	q->v_head = q->v_start;
	q->v_tail = q->v_head + q_sz;
	sys_memmove(q->b_start, q->b_head, q_sz*sizeof(ErtsIOQBinary*));
	q->b_head = q->b_start;
	q->b_tail = q->b_head + q_sz;
    }
    else {   /* move to end to make room */
	sys_memmove(q->v_end-q_sz, q->v_head, q_sz*sizeof(SysIOVec));
	q->v_tail = q->v_end;
	q->v_head = q->v_tail-q_sz;
	sys_memmove(q->b_end-q_sz, q->b_head, q_sz*sizeof(ErtsIOQBinary*));
	q->b_tail = q->b_end;
	q->b_head = q->b_tail-q_sz;
    }

    prepared->queue_iov = NULL;
    prepared->queue_bins = NULL;
    return 0;
}

static int prepare_ioq(PreparedIOQueue *prepared, const ErtsIOQueue *q,
                       const ErtsIOVec *vec, Uint skipbytes)
{
    Uint total = 0, offset;
    int first = 0;
    sys_memset(prepared, 0, sizeof(*prepared));
    if (!q || !q->v_start || !q->b_start || !vec || vec->common.vsize < 0
        || vec->common.size < skipbytes || (q->driver != 0 && q->driver != 1))
        return -1;
    prepared->alct = q->alct;
    prepared->driver = q->driver;
    prepared->size = vec->common.size - skipbytes;
    if (!prepared->size) return 0;
    if (!vec->common.vsize || !vec->common.iov || !vec->common.binv
        || q->size > ((Uint)-1) - prepared->size)
        return -1;
    for (int i=0; i<vec->common.vsize; ++i) {
        Uint len = vec->common.iov[i].iov_len;
        if ((len && !vec->common.iov[i].iov_base) || total > ((Uint)-1) - len)
            return -1;
        total += len;
#ifdef ERTS_KNYTOS
        /* Native qualification covers ordinary binary storage only. Retain the
         * actual backing borrow; reject magic/writable or mismatched spans. */
        if (len && vec->common.binv[i]) {
            Binary *bin = q->driver ? ErlDrvBinary2Binary(&vec->common.binv[i]->driver)
                                    : &vec->common.binv[i]->nif;
            UWord start = (UWord)bin->orig_bytes;
            UWord address = (UWord)vec->common.iov[i].iov_base;
            if (bin->intern.flags != (q->driver ? BIN_FLAG_DRV : 0)
                || bin->orig_size < 0 || address < start || len > (Uint)bin->orig_size
                || address - start > (Uint)bin->orig_size - len)
                return -1;
        }
#endif
    }
    if (total != vec->common.size) return -1;
    offset = skipbytes;
    while (first < vec->common.vsize && vec->common.iov[first].iov_len <= offset) {
        offset -= vec->common.iov[first].iov_len;
        ++first;
    }
    prepared->count = vec->common.vsize - first;
    if ((Uint)prepared->count > ((Uint)-1) / sizeof(*prepared->elements)) return -1;
    prepared->elements = prepared->small;
    if (prepared->count > ERTS_SMALL_IO_QUEUE) {
        prepared->elements = erts_alloc_fnf(q->alct,
            prepared->count * sizeof(*prepared->elements));
        if (!prepared->elements) return -1;
        sys_memset(prepared->elements, 0, prepared->count * sizeof(*prepared->elements));
    }
    /* Capture both input vectors before capacity changes can free aliased queue
     * storage. Borrowed binary backing stays live through the synchronous call. */
    for (int i=0; i<prepared->count; ++i) {
        PreparedIOQueueElement *element = &prepared->elements[i];
        element->iov = vec->common.iov[first+i];
        element->binary = vec->common.binv[first+i];
        if (!i && offset) {
            element->iov.iov_base = (char*)element->iov.iov_base + offset;
            element->iov.iov_len -= offset;
        }
    }
    for (int i=0; i<prepared->count; ++i) {
        PreparedIOQueueElement *element = &prepared->elements[i];
        if (element->iov.iov_len && !element->binary) {
            element->binary = alloc_binary(element->iov.iov_len,
                element->iov.iov_base, &element->iov.iov_base, prepared->driver);
            if (!element->binary) {
                release_prepared(prepared);
                return -1;
            }
            element->owned = 1;
        }
    }
    return 0;
}

static int insert_ioq(ErtsIOQueue *q, ErtsIOVec *vec, Uint skipbytes, int tail)
{
    PreparedIOQueue prepared;
    if (prepare_ioq(&prepared, q, vec, skipbytes)) return -1;
    if (!prepared.size) return 0;
    if ((tail ? q->v_end - q->v_tail : q->v_head - q->v_start) < prepared.count
        && expandq(q, prepared.count, tail, &prepared)) {
        release_prepared(&prepared);
        return -1;
    }
    /* All fallible preparation is complete. Move each new owner once and add
     * one reference per existing owner; publication below cannot reject. */
    for (int step=0; step<prepared.count; ++step) {
        int i = tail ? step : prepared.count - 1 - step;
        PreparedIOQueueElement *element = &prepared.elements[i];
        ErtsIOQBinary *binary = element->binary;
        if (!element->iov.iov_len) continue;
        if (!element->owned) {
            if (prepared.driver) driver_binary_inc_refc(&binary->driver);
            else erts_refc_inc(&binary->nif.intern.refc, 1);
        }
        if (tail) {
            *q->b_tail++ = binary;
            *q->v_tail++ = element->iov;
        } else {
            *--q->b_head = binary;
            *--q->v_head = element->iov;
        }
        element->owned = 0;
    }
    q->size += prepared.size;
    release_prepared(&prepared);
    return 0;
}

/* Append/prepend borrow the input vectors. Rejection preserves both the input
 * and all previously accepted queue work; no partial byte prefix is published. */
int erts_ioq_enqv(ErtsIOQueue *q, ErtsIOVec *vec, Uint skipbytes)
{ return insert_ioq(q, vec, skipbytes, 1); }

int erts_ioq_pushqv(ErtsIOQueue *q, ErtsIOVec *vec, Uint skipbytes)
{ return insert_ioq(q, vec, skipbytes, 0); }


/*
** Remove size bytes from queue head
** Return number of bytes that remain in queue
*/
int erts_ioq_deq(ErtsIOQueue *q, Uint size)
{
    Uint len;

    if ((q == NULL) || (q->size < size))
	return -1;
    q->size -= size;
    while (size > 0) {
	ASSERT(q->v_head != q->v_tail);

	len = q->v_head->iov_len;
	if (len <= size) {
	    size -= len;
            free_binary(*q->b_head, q->driver);
	    *q->b_head++ = NULL;
	    q->v_head++;
	}
	else {
	    q->v_head->iov_base = ((char *)(q->v_head->iov_base)) + size;
	    q->v_head->iov_len -= size;
	    size = 0;
	}
    }

    /* restart pointers (optimised for enq) */
    if (q->v_head == q->v_tail) {
	q->v_head = q->v_tail = q->v_start;
	q->b_head = q->b_tail = q->b_start;
    }
    return 0;
}

Uint erts_ioq_peekqv(const ErtsIOQueue *q, ErtsIOVec *ev) {
    ASSERT(ev);

    if (! q) {
	return (Uint) -1;
    } else {
	if ((ev->common.vsize = q->v_tail - q->v_head) == 0) {
	    ev->common.size = 0;
	    ev->common.iov = NULL;
	    ev->common.binv = NULL;
	} else {
	    ev->common.size = q->size;
	    ev->common.iov = q->v_head;
	    ev->common.binv = q->b_head;
	}
	return q->size;
    }
}

SysIOVec* erts_ioq_peekq(const ErtsIOQueue *q, int* vlenp) /* length of io-vector */
{

    if (q == NULL) {
	*vlenp = -1;
	return NULL;
    }
    if ((*vlenp = (q->v_tail - q->v_head)) == 0)
	return NULL;
    return q->v_head;
}

/* Fills a possibly deep list of chars and binaries into vec
** Small characters are first stored in the buffer buf of length ln
** binaries found are copied and linked into msoh
** Return  vector length on success,
**        -1 on overflow
**        -2 on type error
*/

static ERTS_INLINE void
io_list_to_vec_set_vec(SysIOVec **iov, ErtsIOQBinary ***binv,
                       ErtsIOQBinary *bin, byte *ptr, Uint len,
                       int *vlen)
{
    while (len > MAX_SYSIOVEC_IOVLEN) {
        (*iov)->iov_base = ptr;
        (*iov)->iov_len = MAX_SYSIOVEC_IOVLEN;
        ptr += MAX_SYSIOVEC_IOVLEN;
        len -= MAX_SYSIOVEC_IOVLEN;
        (*iov)++;
        (*vlen)++;
        *(*binv)++ = bin;
    }
    (*iov)->iov_base = ptr;
    (*iov)->iov_len = len;
    *(*binv)++ = bin;
    (*iov)++;
    (*vlen)++;
}

int
erts_ioq_iolist_to_vec(Eterm obj,	  /* io-list */
                       SysIOVec* iov,	  /* io vector */
                       ErtsIOQBinary** binv,       /* binary reference vector */
                       ErtsIOQBinary* cbin,        /* binary to store characters */
                       Uint bin_limit,  /* small binaries limit */
                       int driver)
{
    DECLARE_ESTACK(s);
    Eterm* objp;
    byte *buf  = NULL;
    Uint len = 0;
    Uint csize  = 0;
    int vlen   = 0;
    byte* cptr;

    if (cbin) {
        if (driver) {
            buf = (byte*)cbin->driver.orig_bytes;
            len = cbin->driver.orig_size;
        } else {
            buf = (byte*)cbin->nif.orig_bytes;
            len = cbin->nif.orig_size;
        }
    }
    cptr = buf;

    goto L_jump_start;  /* avoid push */

    while (!ESTACK_ISEMPTY(s)) {
	obj = ESTACK_POP(s);
    L_jump_start:
	if (is_list(obj)) {
	L_iter_list:
	    objp = list_val(obj);
	    obj = CAR(objp);
	    if (is_byte(obj)) {
		if (len == 0)
		    goto L_overflow;
		*buf++ = unsigned_val(obj);
		csize++;
		len--;
	    } else if (is_bitstring(obj)) {
		ESTACK_PUSH(s, CDR(objp));
		goto handle_binary;
	    } else if (is_list(obj)) {
		ESTACK_PUSH(s, CDR(objp));
		goto L_iter_list;    /* on head */
	    } else if (!is_nil(obj)) {
		goto L_type_error;
	    }
	    obj = CDR(objp);
	    if (is_list(obj))
		goto L_iter_list; /* on tail */
	    else if (is_bitstring(obj)) {
		goto handle_binary;
	    } else if (!is_nil(obj)) {
		goto L_type_error;
	    }
	} else if (is_bitstring(obj)) {
            ERTS_DECLARE_DUMMY(Eterm br_flags);
            Uint size_in_bytes;
            Uint offset, size;
            byte *base;
            BinRef *br;

        handle_binary:
            ERTS_PIN_BITSTRING(obj, br_flags, br, base, offset, size);
            ASSERT(TAIL_BITS(size) == 0);

            size_in_bytes = BYTE_SIZE(size);

            if ((br == NULL) ||
                BIT_OFFSET(offset) != 0 ||
                (size_in_bytes < bin_limit)) {
                if (len < size_in_bytes) {
                    goto L_overflow;
                }

                copy_binary_to_buffer(buf, 0, base, offset, size);

                csize += size_in_bytes;
                buf += size_in_bytes;
                len -= size_in_bytes;
            } else {
                ErtsIOQBinary *qbin;

                if (csize != 0) {
                    io_list_to_vec_set_vec(&iov, &binv, cbin,
                                           cptr, csize, &vlen);
                    cptr = buf;
                    csize = 0;
                }

                if (driver) {
                    qbin = (ErtsIOQBinary*)Binary2ErlDrvBinary(br->val);
                } else {
                    qbin = (ErtsIOQBinary*)br->val;
                }

                ASSERT(BIT_OFFSET(offset) == 0);
                io_list_to_vec_set_vec(&iov, &binv, qbin,
                                       &base[BYTE_OFFSET(offset)],
                                       size_in_bytes, &vlen);
            }
        } else if (!is_nil(obj)) {
            goto L_type_error;
        }
    }

    if (csize != 0) {
        io_list_to_vec_set_vec(&iov, &binv, cbin, cptr, csize, &vlen);
    }

    DESTROY_ESTACK(s);
    return vlen;

 L_type_error:
    DESTROY_ESTACK(s);
    return -2;

 L_overflow:
    DESTROY_ESTACK(s);
    return -1;
}

static ERTS_INLINE int
io_list_vec_count(Eterm obj, Uint *v_size,
                  Uint *c_size, Uint *b_size, Uint *in_clist,
                  Uint *p_v_size, Uint *p_c_size, Uint *p_in_clist,
                  Uint blimit)
{
    ERTS_DECLARE_DUMMY(Eterm br_flags);
    ERTS_DECLARE_DUMMY(byte *base);
    Uint offset, size;
    BinRef *br;

    ERTS_GET_BITSTRING_REF(obj, br_flags, br, base, offset, size);

    if (TAIL_BITS(size) != 0) {
        return 1;
    }
    size = BYTE_SIZE(size);

    if (br && BIT_OFFSET(offset) == 0) {
	*b_size += size;
        if (*b_size < size) return 2;
	*in_clist = 0;
        ++*v_size;
        /* If iov_len is smaller then Uint we split the binary into*/
        /* multiple smaller (2GB) elements in the iolist.*/
	*v_size += size / MAX_SYSIOVEC_IOVLEN;
        if (size >= blimit) {
            *p_in_clist = 0;
            ++*p_v_size;
        } else {
            *p_c_size += size;
            if (!*p_in_clist) {
                *p_in_clist = 1;
                ++*p_v_size;
            }
        }
    } else {
	*c_size += size;
        if (*c_size < size) return 2;
	if (!*in_clist) {
	    *in_clist = 1;
	    ++*v_size;
	}
	*p_c_size += size;
	if (!*p_in_clist) {
	    *p_in_clist = 1;
	    ++*p_v_size;
	}
    }

    return 0;
}

#define IO_LIST_VEC_COUNT(obj)                                          \
    do {                                                                \
        switch (io_list_vec_count(obj, &v_size, &c_size,                \
                                  &b_size, &in_clist,                   \
                                  &p_v_size, &p_c_size, &p_in_clist,    \
                                  blimit)) {                            \
        case 1: goto L_type_error;                                      \
        case 2: goto L_overflow_error;                                  \
        default: break;                                                 \
        }                                                               \
    } while(0)

/* 
 * Returns 0 if successful and a non-zero value otherwise.
 *
 * Return values through pointers:
 *    *vsize      - SysIOVec size needed for a writev
 *    *csize      - Number of bytes not in binary (in the common binary)
 *    *pvsize     - SysIOVec size needed if packing small binaries
 *    *pcsize     - Number of bytes in the common binary if packing
 *    *total_size - Total size of iolist in bytes
 */
int
erts_ioq_iolist_vec_len(Eterm obj, int* vsize, Uint* csize,
                        Uint* pvsize, Uint* pcsize,
                        size_t* total_size, Uint blimit)
{
    DECLARE_ESTACK(s);
    Eterm* objp;
    Uint v_size = 0;
    Uint c_size = 0;
    Uint b_size = 0;
    Uint in_clist = 0;
    Uint p_v_size = 0;
    Uint p_c_size = 0;
    Uint p_in_clist = 0;
    size_t total;

    goto L_jump_start;  /* avoid a push */

    while (!ESTACK_ISEMPTY(s)) {
	obj = ESTACK_POP(s);
    L_jump_start:
	if (is_list(obj)) {
	L_iter_list:
	    objp = list_val(obj);
	    obj = CAR(objp);

	    if (is_byte(obj)) {
		c_size++;
		if (c_size == 0) {
		    goto L_overflow_error;
		}
		if (!in_clist) {
		    in_clist = 1;
		    v_size++;
		}
		p_c_size++;
		if (!p_in_clist) {
		    p_in_clist = 1;
		    p_v_size++;
		}
	    }
	    else if (is_bitstring(obj)) {
                IO_LIST_VEC_COUNT(obj);
	    }
	    else if (is_list(obj)) {
		ESTACK_PUSH(s, CDR(objp));
		goto L_iter_list;   /* on head */
	    }
	    else if (!is_nil(obj)) {
		goto L_type_error;
	    }

	    obj = CDR(objp);
	    if (is_list(obj))
		goto L_iter_list;   /* on tail */
	    else if (is_bitstring(obj)) {  /* binary tail is OK */
		IO_LIST_VEC_COUNT(obj);
	    }
	    else if (!is_nil(obj)) {
		goto L_type_error;
	    }
	}
	else if (is_bitstring(obj)) {
	    IO_LIST_VEC_COUNT(obj);
	}
	else if (!is_nil(obj)) {
	    goto L_type_error;
	}
    }

    total = c_size + b_size;
    if (total < c_size) {
	goto L_overflow_error;
    }
    *total_size = total;

    DESTROY_ESTACK(s);
    *vsize = v_size;
    *csize = c_size;
    *pvsize = p_v_size;
    *pcsize = p_c_size;
    return 0;

 L_type_error:
 L_overflow_error:
    DESTROY_ESTACK(s);
    return 1;
}
