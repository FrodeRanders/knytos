#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include "erl_printf_format.h"
static int output(void *unused, char *p, size_t n) { (void)unused; return (int)fwrite(p,1,n,stdout); }
static void format(char *fmt, ...) { va_list ap; va_start(ap,fmt); erts_printf_format(output,NULL,fmt,ap); va_end(ap); }
int main(void) { format("errno_%d\n",INT_MIN); return 0; }
