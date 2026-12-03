#include "config.h"
#include "sys.h"
#include "global.h"
#include "bif.h"
static void (*volatile init)(Process*)=erts_init_empty_process;
static void (*volatile fini)(Process*)=erts_cleanup_empty_process;
static Eterm (*volatile get)(Process*,Eterm)=erts_pd_hash_get;
static Eterm (*volatile put)(Process*,Eterm*,ErtsCodePtr)=put_2;
static Eterm (*volatile keys)(Process*,Eterm*,ErtsCodePtr)=get_keys_0;
static Eterm (*volatile erase)(Process*,Eterm*,ErtsCodePtr)=erase_1;
static Eterm (*volatile fun)(Process*,Eterm,Eterm)=erl_is_function;
static Eterm (*volatile length)(Process*,Eterm*)=erts_trapping_length_1;
int main(void){return !init || !fini || !get || !put || !keys || !erase || !fun || !length;}
