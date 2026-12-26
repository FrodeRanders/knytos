/* SPDX-License-Identifier: Apache-2.0 */
/* Startup reserves the last C worker slot outside the six ERTS records.
 * The Rust service worker owns the moved page, pending call and connection.
 * Only the worker accesses the command buffer and submission flag. */
enum { RPC_SLOT = 7 };
static struct {
    uint8_t bytes[KNYTOS_SERVICE_MAX_PAYLOAD];
    int submitted;
    atomic_int cancel, settled;
} rpc;

static uint32_t rpc_next(struct knytos_service_command *command)
{
    if (rpc.submitted) return KNYTOS_SERVICE_STOP;
    rpc.submitted = 1;
    rpc.bytes[0] = 0;
    rpc.bytes[1] = 255;
    *command = (struct knytos_service_command) {
        .name = (const uint8_t *)"m4.hold", .length = 7,
        .argument = 551,
#ifdef ERTS_KNYTOS_RPC_CLIENT_NODE_PROBE
        .opcode = 7,
#else
        .opcode = 1,
#endif
        .bytes = &rpc.bytes, .bytes_len = 2
    };
    note("BEAM RPC submitting case=551");
    return KNYTOS_SERVICE_NAMED_CALL;
}

static bool rpc_cancelled(void)
{
    return atomic_load_explicit(&rpc.cancel, memory_order_acquire) != 0;
}

static void rpc_complete(uint32_t kind, int32_t status, int64_t value)
{
    assert(kind == KNYTOS_SERVICE_NAMED_CALL);
#if defined(ERTS_KNYTOS_RPC_NODE_PROBE) && !defined(ERTS_KNYTOS_RPC_CLIENT_NODE_PROBE)
    /* The hold service never replies to opcode 1. Dropping its token on
     * shutdown completes the call with knytos_syscall::IPC_REPLY_CANCELLED.
     * This is a scalar result, distinct from a local wait interruption. */
    enum { HELD_REPLY_CANCELLED = -3 };
    if (status == KNYTOS_OK && value == HELD_REPLY_CANCELLED) {
        note("BEAM RPC peer cancelled case=551");
        atomic_store_explicit(&rpc.settled, 1, memory_order_release);
        return;
    }
#endif
    assert(value == 0);
    assert(status == KNYTOS_SERVICE_CANCELLED && rpc_cancelled());
    note("BEAM RPC cancelled case=551");
    atomic_store_explicit(&rpc.settled, 1, memory_order_release);
}

static void rpc_worker(void *unused)
{
    (void)unused;
    knytos_service_worker_run(rpc_next, rpc_complete, rpc_cancelled);
}

static void rpc_cancel(void)
{
    note("BEAM RPC cancellation requested");
    atomic_store_explicit(&rpc.cancel, 1, memory_order_release);
    assert(knytos_thread_signal(RPC_SLOT) == KNYTOS_OK);
}

static void rpc_join(void)
{
    assert(knytos_thread_join(RPC_SLOT) == KNYTOS_OK);
    assert(atomic_load_explicit(&rpc.settled, memory_order_acquire));
    note("BEAM RPC worker joined");
}
