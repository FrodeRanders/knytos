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
#pragma GCC diagnostic pop

int erts_sys_explicit_host_getenv(const char *key, char *value, size_t *size)
{
    if (!key || !value || !size) return -1;
    /* The native C launch context has no environment. A host process's
     * environment is not part of this domain's authority or configuration.
     * Absence leaves both caller outputs unchanged, matching OTP's contract. */
    return 0;
}

void erts_knytos_bootstrap_allocators(void)
{
    /* Real upstream parsers consume these private pointer slots. All strings
     * have static lifetime; no scheduler/allocator table is synthesized. */
    char *arguments[] = {"beam.knytos", "-S1:1", "-SDcpu1:1", "-SDio1", "-A0",
        "-Mutfalse", "-Muacul0", "-Muacful0", "-Muatagsfalse", "-Muasbf", "-Muramvfalse", "-MFefalse",
        "-Mummbcs64", "-Musmbcs64", "-Mulmbcs64", "-Muycs4",
        "-MTtfalse", "-MTmmbcs64", "-MTsmbcs64", "-MTlmbcs64",
        "-MImmbcs64", "-MIsmbcs64", "-MIlmbcs64", NULL};
    int count = sizeof(arguments)/sizeof(arguments[0]) - 1;
    (void)erts_knytos_early_allocator_prefix(&count, arguments);
}
