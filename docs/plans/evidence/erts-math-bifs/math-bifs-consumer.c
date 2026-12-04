#include "config.h"
#include "sys.h"
#include "global.h"
#include "bif.h"
#if defined(NO_ACOSH) || defined(NO_ASINH) || defined(NO_ATANH) || defined(NO_ERF) || defined(NO_ERFC)
#error "Native math qualification requires every optional provider"
#endif
static BifFunction volatile roots[]={math_cos_1,math_cosh_1,math_sin_1,math_sinh_1,math_tan_1,math_tanh_1,math_acos_1,math_acosh_1,math_asin_1,math_asinh_1,math_atan_1,math_atanh_1,math_erf_1,math_erfc_1,math_exp_1,math_log_1,math_log2_1,math_log10_1,math_sqrt_1,math_atan2_2,math_pow_2,math_ceil_1,math_floor_1,math_fmod_2};
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
int main(void){return !roots[0] || !init || !fini;}
