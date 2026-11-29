/* SPDX-License-Identifier: Apache-2.0 */
#ifdef HAVE_CONFIG_H
#include "config.h"
#endif
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-but-set-parameter"
#include "sys.h"
#pragma GCC diagnostic pop
#include "knytos/ethr_diagnostics.h"

/* Native OS boundary corresponding to unix/sys.c and win32/sys.c. An
 * assertion retains its containing owners until native domain abort. */
__decl_noreturn void __noreturn
erl_assert_error(const char *expression, const char *function, const char *file, int line)
{
    ethr_assert_failed(file, line, function, expression);
}
