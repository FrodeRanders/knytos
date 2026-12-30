/* Host qualification patch interface; never linked into the Knytos kernel. */
#include <uacpi/status.h>
uacpi_status knytos_aml_checkpoint(void);
void knytos_aml_fault(uacpi_status);
uacpi_status knytos_aml_opcode(unsigned int);
