/* SPDX-License-Identifier: Apache-2.0 */
#ifdef HAVE_CONFIG_H
#include "config.h"
#endif
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
#include "sys.h"
#include "global.h"
#include "erts_alloc_bootstrap.h"
#include "knytos.h"
#pragma GCC diagnostic pop

int erts_sys_explicit_host_getenv(const char *key, char *value, size_t *size)
{
    if (!key || !size) return -1;
    size_t length = strnlen(key, KNYTOS_ENVIRONMENT_KEY_LIMIT + 1u);
    if (!length || length > KNYTOS_ENVIRONMENT_KEY_LIMIT || memchr(key, '=', length)) return -1;
    uint32_t count = knytos_environment_count();
    for (uint32_t i = 0; i < count; ++i) {
        struct knytos_environment_entry entry;
        if (knytos_environment_entry(i, &entry) != KNYTOS_OK) return -1;
        if (entry.key_length == (size_t)length && !memcmp(key, entry.key, length)) {
            if (!value || entry.value_length >= *size) {
                *size = entry.value_length + 1;
                return -1;
            }
            if (entry.value_length) memcpy(value, entry.value, entry.value_length);
            value[entry.value_length] = 0;
            *size = entry.value_length;
            return 1;
        }
    }
    return 0;
}

static const char *const native_arguments[] = {
    "beam.knytos",
#ifdef ERTS_KNYTOS_SMP_PROBE
    "-S2:2",
#else
    "-S1:1",
#endif
    "-SDcpu1:1", "-SDio1", "-A0",
    "-Mutfalse", "-Muacul0", "-Muacful0", "-Muatagsfalse", "-Muasbf", "-Muramvfalse",
#ifdef ERTS_KNYTOS_KERNEL_PROBE
    /* Pool permanent atoms and metadata with the real shared long-lived
     * allocator. All existing native profile guards remain in force. */
    "-MLetrue",
#endif
    "-MFefalse",
#ifdef ERTS_KNYTOS_KERNEL_PROBE
    "-Mummbcs16", "-Musmbcs16", "-Mulmbcs16", "-Muycs4",
#else
    "-Mummbcs64", "-Musmbcs64", "-Mulmbcs64", "-Muycs4",
#endif
    "-MTtfalse", "-MTmmbcs64", "-MTsmbcs64", "-MTlmbcs64",
#ifdef ERTS_KNYTOS_KERNEL_PROBE
    "-MImmbcs16", "-MIsmbcs16", "-MIlmbcs16",
#else
    "-MImmbcs64", "-MIsmbcs64", "-MIlmbcs64",
#endif
    "-IOt", "1", "-IOp", "1", "-IOs", "false", NULL
};
_Static_assert(sizeof(native_arguments)/sizeof(native_arguments[0]) - 1 <= ERTS_KNYTOS_ARGUMENT_CAPACITY,
               "Reviewed native argument profile exceeds common prefix capacity");

const char *const *erts_knytos_early_profile(unsigned *count)
{
    if (count) *count = sizeof(native_arguments)/sizeof(native_arguments[0]) - 1;
    return native_arguments;
}

void erts_knytos_bootstrap_allocators(void)
{
    /* Real upstream parsers consume these private pointer slots. All strings
     * have static lifetime; no scheduler/allocator table is synthesized. */
    char *arguments[ERTS_KNYTOS_ARGUMENT_CAPACITY + 1] = {NULL};
    int count = sizeof(native_arguments)/sizeof(native_arguments[0]) - 1 - 6;
    for (int i = 0; i < count; ++i) arguments[i] = (char *)native_arguments[i];
    (void)erts_knytos_early_allocator_prefix(&count, arguments);
}
