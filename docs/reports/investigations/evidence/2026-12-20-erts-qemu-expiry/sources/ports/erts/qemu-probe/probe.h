/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef KNYTOS_QEMU_TIMER_PROBE_H
#define KNYTOS_QEMU_TIMER_PROBE_H
#include <stdint.h>
void knytos_probe_poll_begin(int64_t requested);
void knytos_probe_poll_return(int result);
void knytos_probe_timers_begin(void);
void knytos_probe_finish(void);
void knytos_probe_vtimer(uint32_t cpu, uint64_t cval, uint64_t offset,
                        uint64_t period);
#endif
