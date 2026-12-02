/* SPDX-License-Identifier: Apache-2.0 */
#ifdef HAVE_CONFIG_H
#include "config.h"
#endif
#include "sys.h"
#include "global.h"

/* Native platform identity, independent of application-supplied configuration.
 * Informational labels, not a platform classification or kernel attestation.
 * No os_version provider: Knytos exposes no runtime kernel-release query yet. */
char os_type[]="knytos";
void os_flavor(char *buffer,unsigned capacity)
{
    static const char flavor[]="native";
    if (!buffer || capacity<sizeof(flavor))
        erts_thr_fatal_error(EINVAL,"copy native OS flavor");
    sys_memcpy(buffer,flavor,sizeof(flavor));
}
