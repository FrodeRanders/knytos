/*
 * %CopyrightBegin%
 *
 * SPDX-License-Identifier: Apache-2.0
 *
 * Copyright Ericsson AB 1996-2026. All Rights Reserved.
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
#ifdef ERTS_KNYTOS
#include "knytos.h"
#include "erts_table_core.h"
#include "erts_bif_core.h"
static unsigned native_export_phase,native_export_creation,native_export_objects,native_export_initialized,native_lambda_reservations,native_lambdas;
static unsigned native_code_exports;
#include "erts_code_lifecycle.h"
#endif
#include "erl_vm.h"
#include "global.h"
#include "export.h"
#include "hash.h"
#include "jit/beam_asm.h"
#include "erl_global_literals.h"

#define EXPORT_INITIAL_SIZE   4000
#define EXPORT_LIMIT          (512*1024)

#ifdef DEBUG
#  define IF_DEBUG(x) x
#else
#  define IF_DEBUG(x)
#endif

static void create_shared_lambda(Export *export)
{
    ErlFunThing *lambda;
    struct erl_off_heap_header **ohp;

    lambda = (ErlFunThing*)erts_global_literal_allocate(ERL_FUN_SIZE, &ohp);
#ifdef ERTS_KNYTOS
    ++native_lambda_reservations;
#endif

    lambda->thing_word = MAKE_FUN_HEADER(export->info.mfa.arity, 0, 1);
    lambda->entry.exp = export;

    export->lambda = make_fun(lambda);

    erts_global_literal_register(&export->lambda);
#ifdef ERTS_KNYTOS
    ++native_lambdas;
#endif
}

static HashValue export_hash(const Export *export)
{
    return (atom_val(export->info.mfa.module) *
            atom_val(export->info.mfa.function)) ^
           export->info.mfa.arity;
}

static int export_cmp(const Export *lhs, const Export *rhs)
{
    return !(lhs->info.mfa.module == rhs->info.mfa.module &&
             lhs->info.mfa.function == rhs->info.mfa.function &&
             lhs->info.mfa.arity == rhs->info.mfa.arity);
}

static void export_init(Export *dst, const Export *template)
{
#ifdef ERTS_KNYTOS
    if (!knytos_thread_is_startup() || (native_export_creation!=1 && native_export_creation!=3))
        erts_thr_fatal_error(EINVAL,"initialize native startup export");
    /* The actual staging allocator has accepted and charged its private blob. */
    ++native_export_objects;
#endif
    sys_memset(&dst->info.u, 0, sizeof(dst->info.u));
    dst->info.gen_bp = NULL;
    dst->info.mfa.module = template->info.mfa.module;
    dst->info.mfa.function = template->info.mfa.function;
    dst->info.mfa.arity = template->info.mfa.arity;
    dst->bif_number = -1;
    dst->is_bif_traced = 0;

    create_shared_lambda(dst);

    sys_memset(&dst->trampoline, 0, sizeof(dst->trampoline));

    if (BeamOpsAreInitialized()) {
        dst->trampoline.common.op = BeamOpCodeAddr(op_call_error_handler);
    }

    for (int ix = 0; ix < ERTS_NUM_CODE_IX; ix++) {
        erts_activate_export_trampoline(dst, ix);
    }
#ifdef ERTS_KNYTOS
    ++native_export_initialized;
    if (native_export_creation==3) ++native_code_exports;
#endif

#ifdef BEAMASM
    dst->dispatch.addresses[ERTS_SAVE_CALLS_CODE_IX] =
        beam_save_calls_export;
#endif
}

static void export_stage(Export *export,
                         ErtsCodeIndex src_ix,
                         ErtsCodeIndex dst_ix)
{
    ErtsDispatchable *dispatch = &export->dispatch;
    dispatch->addresses[dst_ix] = dispatch->addresses[src_ix];
}

#define ERTS_CODE_STAGED_PREFIX export
#define ERTS_CODE_STAGED_OBJECT_TYPE Export
#define ERTS_CODE_STAGED_OBJECT_HASH export_hash
#define ERTS_CODE_STAGED_OBJECT_COMPARE export_cmp
#define ERTS_CODE_STAGED_OBJECT_INITIALIZE export_init
#define ERTS_CODE_STAGED_OBJECT_STAGE export_stage
#define ERTS_CODE_STAGED_OBJECT_ALLOC_TYPE ERTS_ALC_T_EXPORT
#define ERTS_CODE_STAGED_TABLE_ALLOC_TYPE ERTS_ALC_T_EXPORT_TABLE
#define ERTS_CODE_STAGED_TABLE_INITIAL_SIZE EXPORT_INITIAL_SIZE
#define ERTS_CODE_STAGED_TABLE_LIMIT EXPORT_LIMIT

#define ERTS_CODE_STAGED_WANT_GET
#define ERTS_CODE_STAGED_WANT_PUT
#define ERTS_CODE_STAGED_WANT_LIST
#define ERTS_CODE_STAGED_WANT_LIST_SIZE
#define ERTS_CODE_STAGED_WANT_ENTRY_BYTES
#define ERTS_CODE_STAGED_WANT_TABLE_SIZE
#define ERTS_CODE_STAGED_WANT_INFO

#include "erl_code_staged.h"

void
init_export_table(void)
{
#ifdef ERTS_KNYTOS
    if (!knytos_thread_is_startup() || native_export_phase || erts_knytos_table_core_phase()!=1)
        erts_thr_fatal_error(EINVAL,"initialize native export tables");
    native_export_phase=1;
    erts_knytos_table_index_begin(0);
#endif
    export_staged_init();
#ifdef ERTS_KNYTOS
    erts_knytos_table_index_end(0);
    native_export_phase=2;
#endif
}

void
export_info(fmtfn_t to, void *to_arg)
{
    export_staged_info(to, to_arg);
}

/*
 * Return a pointer to the export entry for the given function,
 * or NULL otherwise.  Notes:
 *
 * 1) BIFs have export entries and can be called through
 *    a wrapper in the export entry.
 * 2) Functions referenced by a loaded module, but not yet loaded
 *    also have export entries.  The export entry contains
 *    a wrapper which invokes the error handler if a function is
 *    called through such an export entry.
 * 3) This function is suitable for the implementation of erlang:apply/3.
 */
const Export *erts_find_export_entry(Eterm m, Eterm f, unsigned a,
                                     ErtsCodeIndex code_ix);

const Export *erts_find_export_entry(Eterm m, Eterm f, unsigned a,
                                     ErtsCodeIndex code_ix)
{
    export_template_t template;
    Export *object;

    object = export_staged_init_template(&template);
    object->info.mfa.module = m;
    object->info.mfa.function = f;
    object->info.mfa.arity = a;

    return export_staged_get(&template, code_ix);
}

/*
 * Find the export entry for a loaded function.
 * Returns a NULL pointer if the given function is not loaded, or
 * a pointer to the export entry.
 *
 * Note: This function never returns export entries for BIFs
 * or functions which are not yet loaded.  This makes it suitable
 * for use by the erlang:function_exported/3 BIF or whenever you
 * cannot depend on the error_handler.
 */
const Export *erts_find_function(Eterm m, Eterm f, unsigned int a,
                                 ErtsCodeIndex code_ix)
{
    const Export *export = erts_find_export_entry(m, f, a, code_ix);

    if (export == NULL
        || (erts_is_export_trampoline_active(export, code_ix) &&
            !BeamIsOpCode(export->trampoline.common.op,
                          op_i_generic_breakpoint))) {
        return NULL;
    }

    return export;
}

/*
 * Returns a pointer to an existing export entry for a MFA,
 * or creates a new one and returns the pointer.
 *
 * This function acts on the staging export table. It should only be used
 * to load new code.
 */

Export *erts_export_put(Eterm mod, Eterm func, unsigned int arity)
{
#ifdef ERTS_KNYTOS
    if (!knytos_thread_is_startup())
        erts_thr_fatal_error(EINVAL,"create native startup export");
    int allowed=native_export_creation==1;
    if (native_export_creation==3) {
        allowed=(!native_code_exports && mod==am_erts_internal
                 && func==am_wait_release_literal_area_switch && arity==1)
            || (native_code_exports==1 && mod==am_erts_code_purger
                && func==am_pending_purge_lambda && arity==3);
    }
    if (!allowed)
        erts_thr_fatal_error(EINVAL,"create native startup export");
#endif
    export_template_t template;
    Export *object;

    ASSERT(is_atom(mod));
    ASSERT(is_atom(func));

    object = export_staged_init_template(&template);
    object->info.mfa.module = mod;
    object->info.mfa.function = func;
    object->info.mfa.arity = arity;

    return export_staged_put(&template);
}

/*
 * Find the existing export entry for M:F/A. Failing that, create a stub
 * export entry (making a call through it will cause the error_handler to
 * be called).
 *
 * Stub export entries will be placed in the staging export table.
 */

Export *erts_export_get_or_make_stub(Eterm mod, Eterm func, unsigned int arity)
{
#ifdef ERTS_KNYTOS
    if (!knytos_thread_is_startup() || native_export_creation!=1)
        erts_thr_fatal_error(EINVAL,"create native startup export");
#endif
    export_template_t template;
    Export *object;

    ASSERT(is_atom(mod));
    ASSERT(is_atom(func));

    object = export_staged_init_template(&template);
    object->info.mfa.module = mod;
    object->info.mfa.function = func;
    object->info.mfa.arity = arity;

    return export_staged_upsert(&template);
}

Export *export_list(int i, ErtsCodeIndex code_ix)
{
    return export_staged_list(i, code_ix);
}

int export_list_size(ErtsCodeIndex code_ix)
{
    return export_staged_list_size(code_ix);
}

int export_table_sz(void)
{
    return export_staged_table_size();
}

int export_entries_sz(void)
{
    return export_staged_entry_bytes();
}

const Export *export_get(const Export *e)
{
    export_template_t template;
    Export *object;

    object = export_staged_init_template(&template);
    object->info.mfa.module = e->info.mfa.module;
    object->info.mfa.function = e->info.mfa.function;
    object->info.mfa.arity = e->info.mfa.arity;

    return export_staged_get(&template, erts_active_code_ix());
}

void export_start_staging(void)
{
    export_staged_start_staging();
}

void export_end_staging(int commit)
{
    export_staged_end_staging(commit);
}


#ifdef ERTS_KNYTOS
void erts_knytos_export_snapshot(struct erts_knytos_table_snapshot *value)
{
    struct erts_knytos_index_prefix *v=&value->exports;
    value->export_phase=native_export_phase;
    erts_knytos_table_index_prefix(0,v);
    value->export_lock=v->started!=0;
    for (unsigned i=0;i<v->hashes;++i) {
        IndexTable *t=&export_tables[i];HashInfo h;hash_get_info(&h,&t->htable);
        if (!h.objs && !h.used && !h.depth) ++v->empty_hashes;
        v->bucket_slots+=h.size;
        if (t->htable.fun.hash==(H_FUN)export_staged_hash && t->htable.fun.cmp==(HCMP_FUN)export_staged_cmp
            && t->htable.fun.alloc==(HALLOC_FUN)export_staged_alloc && t->htable.fun.free==(HFREE_FUN)export_staged_free) ++v->callbacks;
    }
    for (unsigned i=0;i<v->directories;++i) {
        IndexTable *t=&export_tables[i];
        if (!t->size && !t->entries && t->seg_table && t->limit==EXPORT_LIMIT) ++v->empty_tables;
    }
    if (value->export_lock) value->export_bytes=erts_atomic_read_nob(&export_total_entries_bytes);
}
#endif

#ifdef ERTS_KNYTOS
void erts_knytos_export_creation_begin(void)
{
    if (!knytos_thread_is_startup() || native_export_phase!=2 || native_export_creation)
        erts_thr_fatal_error(EINVAL,"begin native startup exports");
    for (unsigned i=0;i<ERTS_NUM_CODE_IX;++i)
        if (export_tables[i].entries || export_tables[i].htable.nobjs)
            erts_thr_fatal_error(EINVAL,"require empty native exports");
    native_export_creation=1;
}
void erts_knytos_export_creation_end(void)
{
    if (!knytos_thread_is_startup() || native_export_creation!=1
        || native_export_initialized!=native_export_objects || native_lambdas!=native_export_objects)
        erts_thr_fatal_error(EINVAL,"finish native startup exports");
    native_export_creation=2;
}
void erts_knytos_export_objects_snapshot(struct erts_knytos_bif_snapshot *v)
{
    v->export_creation=native_export_creation;v->private_exports=native_export_objects;
    v->initialized_exports=native_export_initialized;v->lambda_reservations=native_lambda_reservations;v->lambdas=native_lambdas;
    if (native_export_phase==2) {
        v->export_bytes=erts_atomic_read_nob(&export_total_entries_bytes);
        for (unsigned i=0;i<ERTS_NUM_CODE_IX;++i) {
            HashInfo h;hash_get_info(&h,&export_tables[i].htable);
            v->hash_objects[i]=h.objs;v->entries[i]=export_tables[i].entries;
            v->segments[i]=export_tables[i].size/INDEX_PAGE_SIZE;
        }
    }
}
#endif

#ifdef ERTS_KNYTOS
void erts_knytos_code_exports_begin(void)
{
    if (!knytos_thread_is_startup() || native_export_phase!=2 || native_export_creation!=2
        || native_code_exports || !erts_knytos_bif_core_ready())
        erts_thr_fatal_error(EINVAL,"begin native code metadata exports");
    native_export_creation=3;
}
void erts_knytos_code_exports_end(void)
{
    if (!knytos_thread_is_startup() || native_export_creation!=3 || native_code_exports!=2
        || native_export_initialized!=native_export_objects || native_lambdas!=native_export_objects)
        erts_thr_fatal_error(EINVAL,"finish native code metadata exports");
    native_export_creation=4;
}
#endif
