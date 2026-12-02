#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_term_hashing.h"
#include "erl_map.h"
#include "erl_bits.h"
#include "big.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static Uint32 (*volatile portable)(Eterm)=make_hash2;
static UWord (*volatile internal)(Eterm)=erts_internal_hash;
static Eterm (*volatile maps)(ErtsHeapFactory*,Eterm*,Eterm*,Uint)=erts_map_from_ks_and_vs;
static Eterm (*volatile bits)(ErtsHeapFactory*,Uint,Uint,byte**)=erts_hfact_new_bitstring;
static void (*volatile factory)(ErtsHeapFactory*,Eterm*,Uint,ErlOffHeap*)=erts_factory_static_init;
static Eterm (*volatile big)(Uint64,Eterm**)=erts_uint64_to_big;
static void (*volatile block)(ErtsBlockHashState*,const byte*,Uint,Uint32)=erts_block_hash_init;
static int (*volatile iov)(Uint32*,Uint*,ErtsIovBlockHashState*)=erts_iov_block_hash;
int main(void){return !atoms || !portable || !internal || !maps || !bits || !factory || !big || !block || !iov;}
