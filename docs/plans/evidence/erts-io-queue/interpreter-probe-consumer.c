extern void init_emulator(void);
static void (*volatile init)(void)=init_emulator;
int main(void){return !init;}
