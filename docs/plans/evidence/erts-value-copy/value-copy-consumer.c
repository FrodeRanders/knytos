#include "config.h"
#include "sys.h"
#include "global.h"
#include "beam_common.h"
#include "erl_map.h"
#include "erl_bits.h"
#include "erl_term_hashing.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static Uint (*volatile size)(Eterm,erts_literal_area_t*)=size_object_x;
static Eterm (*volatile copy)(Eterm,Uint,Eterm**,ErlOffHeap*,Uint*,erts_literal_area_t*)=copy_struct_x;
static Eterm (*volatile lookup)(Eterm,Eterm)=get_map_element;
static Eterm (*volatile lookup_hash)(Eterm,Eterm,erts_ihash_t)=get_map_element_hash;
static int (*volatile fun)(Eterm,Uint)=is_function2;
static Eterm (*volatile maps)(ErtsHeapFactory*,Eterm*,Eterm*,Uint)=erts_map_from_ks_and_vs;
static Eterm (*volatile bits)(ErtsHeapFactory*,Uint,Uint,byte**)=erts_hfact_new_bitstring;
static void (*volatile factory)(ErtsHeapFactory*,Eterm*,Uint,ErlOffHeap*)=erts_factory_static_init;
static Uint32 (*volatile portable)(Eterm)=make_hash2;
int main(void){return !atoms || !size || !copy || !lookup || !lookup_hash || !fun || !maps || !bits || !factory || !portable;}
