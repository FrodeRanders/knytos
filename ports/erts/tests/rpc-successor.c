/* SPDX-License-Identifier: Apache-2.0 */
/* The Rust worker owns the bound connection and each pending operation.
 * Only this worker advances the sequence. No failed command is replayed. */
#include <assert.h>
#include <stdio.h>
#include "knytos.h"

enum { LOOKUP, LATE_REPLY, REPORT_SEQUENCE, DONE };
static unsigned phase;

static uint32_t next_command(struct knytos_service_command *command)
{
    if (phase == DONE) return KNYTOS_SERVICE_STOP;
    *command = (struct knytos_service_command) {
        .name = (const uint8_t *)"m4.hold", .length = 7,
        .argument = 551, .opcode = phase == LATE_REPLY ? 2 : 6
    };
    return phase == LOOKUP ? KNYTOS_SERVICE_LOOKUP : KNYTOS_SERVICE_BOUND_CALL;
}

static void complete(uint32_t kind, int32_t status, int64_t value)
{
    assert(status == KNYTOS_OK);
    assert(kind == (phase == LOOKUP ? KNYTOS_SERVICE_LOOKUP : KNYTOS_SERVICE_BOUND_CALL));
    if (phase == LOOKUP) {
        assert(value == 0);
    } else if (phase == LATE_REPLY) {
        /* The server returns 42 only if the held reply was rejected. */
        assert(value == 42);
    } else {
        assert(phase == REPORT_SEQUENCE && value == 1);
    }
    ++phase;
}

static bool cancelled(void)
{
    return knytos_shutdown_requested();
}

static void worker(void *unused)
{
    (void)unused;
    knytos_service_worker_run(next_command, complete, cancelled);
    assert(phase == DONE);
}

int main(void)
{
    puts("RPC successor checking case=551");
    assert(knytos_thread_start(1, 0, worker, NULL) == KNYTOS_OK);
    assert(knytos_thread_join(1) == KNYTOS_OK);
    puts("RPC successor joined rejection=42 sequence=1");
    return 0;
}
