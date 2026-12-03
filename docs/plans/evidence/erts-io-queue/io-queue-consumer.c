#include "config.h"
#include "sys.h"
#include "global.h"
#include "erl_io_queue.h"
#include "erts_bif_core.h"
extern void init_atom_table(void);
static void (*volatile atoms)(void)=init_atom_table;
static void (*volatile startup)(void)=erts_knytos_init_bif_core;
static void (*volatile init)(ErtsIOQueue*,ErtsAlcType_t,int)=erts_ioq_init;
static void (*volatile clear)(ErtsIOQueue*)=erts_ioq_clear;
static int (*volatile append)(ErtsIOQueue*,ErtsIOVec*,Uint)=erts_ioq_enqv;
static int (*volatile prepend)(ErtsIOQueue*,ErtsIOVec*,Uint)=erts_ioq_pushqv;
static int (*volatile drain)(ErtsIOQueue*,Uint)=erts_ioq_deq;
static SysIOVec *(*volatile peek)(const ErtsIOQueue*,int*)=erts_ioq_peekq;
int main(void){return !atoms || !startup || !init || !clear || !append || !prepend || !drain || !peek;}
