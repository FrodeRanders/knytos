#ifndef KNYTOS_C_ABI_H
#define KNYTOS_C_ABI_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Original immutable launch environment, separate from the writable envp/environ
 * copy passed to main. Data pointers remain borrowed for the domain lifetime;
 * never free them. Entries come from the typed env manifest record. */
enum { KNYTOS_ENVIRONMENT_KEY_LIMIT = 256, KNYTOS_ENVIRONMENT_VALUE_LIMIT = 4096, KNYTOS_ENVIRONMENT_ENTRY_LIMIT = 128 };
struct knytos_environment_entry { const uint8_t *key; size_t key_length; const uint8_t *value; size_t value_length; };
uint32_t knytos_environment_count(void);
/* Invalid index/output preserves the complete output structure. */
int32_t knytos_environment_entry(uint32_t index, struct knytos_environment_entry *output);
enum { KNYTOS_OK = 0, KNYTOS_INVALID = 1, KNYTOS_UNAVAILABLE = 2, KNYTOS_OVERFLOW = 3 };
enum { KNYTOS_DEADLINE = 4, KNYTOS_WAIT_REJECTED = 5, KNYTOS_SHUTDOWN = 6 };
#ifdef KNYTOS_NATIVE_WORKERS
enum { KNYTOS_BUSY = 7 };
enum { KNYTOS_THREAD_SLOT_LIMIT = 7 };
/* Worker slots are 1 through slot_capacity(), bounded by SLOT_LIMIT. Slot 0
 * denotes startup. Capacity follows the trusted launch's private CQ grant;
 * it does not reserve kernel thread or stack admission. */
uint32_t knytos_thread_slot_capacity(void);
typedef void (*knytos_thread_entry)(void *);
int32_t knytos_thread_start(uint32_t slot, uint32_t lp, knytos_thread_entry entry, void *argument);
int32_t knytos_thread_join(uint32_t slot);
bool knytos_thread_is_startup(void);
/* Terminal worker exit runs TSD destructors before dropping participant
 * identity. No live Rust owner or guard may require stack unwinding.
 * Startup and recursive exit from TSD cleanup abort the domain. */
_Noreturn void knytos_thread_exit(void);
/* Up to 16 live keys. Keys are never reused. Values are borrowed pointers,
 * cleared at callback return or key deletion.
 * The caller retains pointees and synchronizes key deletion with users. */
int32_t knytos_tsd_key_create(uint64_t *key);
/* Optional callback for non-NULL values after worker callback return. Values
 * clear before invocation. Up to four passes allow callbacks to rearm values.
 * Further rearming aborts the domain. Retain callback code and pointees through
 * exit cleanup. Key deletion suppresses callbacks not yet captured by cleanup.
 * Startup TSD values require explicit cleanup before terminal C exit. */
typedef void (*knytos_tsd_destructor)(void *);
int32_t knytos_tsd_key_create_with_destructor(uint64_t *key, knytos_tsd_destructor destructor);
int32_t knytos_tsd_key_delete(uint64_t key);
int32_t knytos_tsd_set(uint64_t key, void *value);
/* NULL also denotes a stale key or a caller outside the worker roster. */
void *knytos_tsd_get(uint64_t key);
int32_t knytos_thread_wait(uint32_t timeout_ms);
/* Arrange an explicit terminal path before using an event-only private wait. */
int32_t knytos_thread_wait_event(void);
int32_t knytos_thread_signal(uint32_t slot);
/* The elected registered participant may borrow the sole CQ zero cursor.
 * An overlapping wait returns KNYTOS_BUSY. Same timeout units as event_wait. */
int32_t knytos_worker_event_wait(int64_t timeout_ms);
/* Startup can assign lifecycle delivery to CQ zero before starting workers.
 * Private synchronization then relies on peer readiness and terminal policy. */
int32_t knytos_shutdown_via_reactor(void);

/* Native pollset prerequisite: startup is the sole CQ-zero reactor for the
 * entire object's lifetime. Exclude all other CQ-zero readers/submissions
 * that need their ring records; ordinary event_wait rejects BUSY meanwhile.
 * Eight owned buffer-free timers, each with a domain-local never-reused token.
 * This is not a descriptor/socket readiness or common ERTS poll API. */
enum { KNYTOS_POLLSET_INTERRUPTED = 13, KNYTOS_POLLSET_CAPACITY = 8 };
struct knytos_pollset;
/* Typed user-heap bytes, excluding allocator overhead and kernel records. */
size_t knytos_pollset_storage_size(void);
struct knytos_poll_result { uint64_t token; int64_t result; int32_t status; uint32_t reserved; };
/* Create/timer/wait commit their outputs only on KNYTOS_OK. Other statuses
 * preserve output and every accepted source. Timer submission failure leaves
 * prior work intact; full capacity rejects before accepting another timer. */
int32_t knytos_pollset_create(struct knytos_pollset **output);
int32_t knytos_pollset_timer(struct knytos_pollset *set, uint64_t milliseconds, uint64_t *token);
/* One-shot real terminal observation; result.status describes the operation.
 * -1 indefinite needs an arranged interrupt/lifecycle terminal path; >=0 ms
 * keeps one monotonic budget across hints. Wait rejection is not timeout.
 * Deadline/interrupt retains all sources. Reset, recheck, then wait. */
int32_t knytos_pollset_wait(struct knytos_pollset *set, int64_t timeout_ms, struct knytos_poll_result *output);
/* During authenticated shutdown only. Pass the earliest absolute lifecycle
 * deadline_ms observed by startup. The pollset remembers tighter bounds.
 * UNAVAILABLE without a request, SHUTDOWN on drain expiry, DEADLINE for the
 * local timeout. Only OK consumes a source and writes output. No cleanup ack. */
int32_t knytos_pollset_wait_drain(struct knytos_pollset *set, int64_t timeout_ms,
                                  uint64_t deadline_ms, struct knytos_poll_result *output);
int32_t knytos_pollset_cancel(struct knytos_pollset *set, uint64_t token);
/* Peers may only set=1; retain the object through their exact joins. Startup
 * alone may reset=0 or call other methods. All pointers are live/aligned and
 * output storage is disjoint from the object throughout each call. */
int32_t knytos_pollset_interrupt(const struct knytos_pollset *set, uint32_t value);
/* Exclusive lifetime access consumes the object after all peer borrows end.
 * Cancels remaining local timers before freeing. Unclosed C exit aborts and
 * retains the complete owner rather than freeing typed bytes as plain C heap. */
int32_t knytos_pollset_destroy(struct knytos_pollset *set);

struct knytos_mutex;
/* Manual-reset event, initially reset, with one waiter. Set persists until
 * reset. Keep it live through waits. Indefinite waits need a terminal path.
 * Destruction requires exclusive lifetime access and rejects a live waiter. */
struct knytos_event;
struct knytos_event *knytos_event_create(void);
int32_t knytos_event_destroy(struct knytos_event *event);
int32_t knytos_event_set(const struct knytos_event *event);
int32_t knytos_event_reset(const struct knytos_event *event);
/* -1 waits indefinitely, nonnegative milliseconds use one total deadline. */
int32_t knytos_event_wait_on(const struct knytos_event *event, int64_t timeout_ms);
struct knytos_condition;
struct knytos_mutex *knytos_mutex_create(void);
int32_t knytos_mutex_destroy(struct knytos_mutex *mutex);
int32_t knytos_mutex_try_lock(const struct knytos_mutex *mutex);
int32_t knytos_mutex_lock(const struct knytos_mutex *mutex, uint32_t timeout_ms);
/* Event-only acquisition requires a retained mutex, an unlock producer and
 * an explicit terminal path. Wait rejection and shutdown remain distinct. */
int32_t knytos_mutex_lock_event(const struct knytos_mutex *mutex);
int32_t knytos_mutex_unlock(const struct knytos_mutex *mutex);

struct knytos_condition *knytos_condition_create(void);
int32_t knytos_condition_destroy(struct knytos_condition *condition);
/* The caller owns mutex on entry. Only KNYTOS_OK reacquires it. The same
 * timeout budget covers the condition wait and the subsequent lock. */
int32_t knytos_condition_wait(const struct knytos_condition *condition,
                             const struct knytos_mutex *mutex, uint32_t timeout_ms);
/* Event-only condition phase with explicit terminal path. Reacquisition uses
 * its own timeout after selection. As above, only OK guarantees ownership. */
int32_t knytos_condition_wait_event(const struct knytos_condition *condition,
                                   const struct knytos_mutex *mutex, uint32_t reacquire_ms);
/* Selection and reacquisition both wait for events without deadlines. Retain
 * both objects and provide selection, unlock and shutdown progress. */
int32_t knytos_condition_wait_event_unbounded(const struct knytos_condition *condition,
                                             const struct knytos_mutex *mutex);
/* all == 0 selects one registered waiter. Nonzero selects all. */
int32_t knytos_condition_signal(const struct knytos_condition *condition, uint32_t all);

struct knytos_rwlock;
struct knytos_rwlock *knytos_rwlock_create(void);
/* Requested heap bytes behind the opaque object, excluding allocator overhead. */
size_t knytos_rwlock_storage_size(void);
int32_t knytos_rwlock_destroy(struct knytos_rwlock *lock);
/* Shared acquisition may nest for the same participant. A queued writer
 * blocks new readers. Exclusive acquisition cannot nest or upgrade. */
int32_t knytos_rwlock_try_read(const struct knytos_rwlock *lock);
int32_t knytos_rwlock_try_write(const struct knytos_rwlock *lock);
/* Both event-only acquisitions retain the lock through the wait. Provide
 * unlock producers and a terminal shutdown path before entering either. */
int32_t knytos_rwlock_read_event(const struct knytos_rwlock *lock);
int32_t knytos_rwlock_write_event(const struct knytos_rwlock *lock);
int32_t knytos_rwlock_read(const struct knytos_rwlock *lock, uint32_t timeout_ms);
int32_t knytos_rwlock_write(const struct knytos_rwlock *lock, uint32_t timeout_ms);
int32_t knytos_rwlock_unlock(const struct knytos_rwlock *lock);
#endif
#ifdef KNYTOS_SERVICE_WORKER
enum { KNYTOS_LOG_DEBUG, KNYTOS_LOG_INFO, KNYTOS_LOG_WARNING, KNYTOS_LOG_ERROR };
/* Write one diagnostic record in the caller's EL0 log context. */
int32_t knytos_atomvm_log(uint32_t level, const uint8_t *bytes, size_t length);
enum { KNYTOS_SERVICE_UNAUTHORIZED = 8, KNYTOS_SERVICE_UNEXPECTED_REPLY = 9 };
enum { KNYTOS_SERVICE_CANCELLED = 10, KNYTOS_SERVICE_NOT_FOUND = 11 };
enum { KNYTOS_SERVICE_BYTE_REPLY = 12, KNYTOS_SERVICE_MAX_PAYLOAD = 4096 };
enum { KNYTOS_SERVICE_STOP, KNYTOS_SERVICE_NAMED_CALL, KNYTOS_SERVICE_LOOKUP,
    KNYTOS_SERVICE_BOUND_CALL, KNYTOS_SERVICE_RELEASE, KNYTOS_SERVICE_SUBSCRIBE,
    KNYTOS_SERVICE_UNSUBSCRIBE };
struct knytos_service_command {
    const uint8_t *name;
    size_t length;
    int64_t argument;
    uint32_t opcode;
    uint8_t (*bytes)[KNYTOS_SERVICE_MAX_PAYLOAD];
    size_t bytes_len;
};
/* The worker owns all connections. next initializes a command for lookup
 * or call. The name stays live and the worker may overwrite bytes until
 * complete. A BYTE_REPLY result gives the initialized byte count. */
void knytos_service_worker_run(uint32_t (*next)(struct knytos_service_command *),
                               void (*complete)(uint32_t, int32_t, int64_t),
                               bool (*cancelled)(void));
/* Scheduler checkpoint on CQ zero. BUSY means the watch is still pending. */
int32_t knytos_service_watch_poll(void);
#endif
struct knytos_allocation_stats { uint64_t blocks, requested_bytes, peak_requested_bytes; };
struct knytos_abi_pair { uint64_t unsigned_value; int64_t signed_value; double floating_value; };
uint32_t knytos_abi_version(void);
int32_t knytos_clock_monotonic_ns(uint64_t *result);
/* Ordinary profiles return UNAVAILABLE. The service-worker profile queries
 * the signed time=call grant on the caller's private CQ with one 1 s budget.
 * Only synchronized snapshots produce UTC nanoseconds; all errors preserve
 * result. This can block and is not an async-signal or security-time API. */
int32_t knytos_clock_realtime_ns(uint64_t *result);
/* A copied synchronized sample. These scalars own no resource and assert no
 * later synchronization or UTC accuracy bound. Reserved must remain zero. */
struct knytos_realtime_sample {
    uint64_t utc_ns, monotonic_ticks, counter_frequency_hz;
    int64_t drift_ppb;
    uint64_t last_sync_age_ms;
    uint32_t uncertainty_ms, reserved;
};
/* Same signed-grant, blocking budget, cleanup and error-output contract as
 * realtime_ns. Ordinary and worker-libc profiles return UNAVAILABLE. */
int32_t knytos_clock_realtime_sample(struct knytos_realtime_sample *result);
/* Local scalar counter read and drift-adjusted estimate from one immutable
 * sample. No allocation, RPC, wait, refresh or retry. max_elapsed_ns bounds
 * nominal elapsed time since the sample, not NTP age or UTC uncertainty.
 * Exceeding it returns DEADLINE; changed frequency/reversed counter returns
 * UNAVAILABLE; malformed sample returns INVALID; overflow returns OVERFLOW.
 * Errors preserve result. All profiles support projection of a supplied
 * sample. Caller keeps sample immutable for the call and result disjoint.
 * These are ordinary userspace APIs, not IRQ/signal or security-time APIs. */
int32_t knytos_clock_sample_project_ns(const struct knytos_realtime_sample *sample,
                                     uint64_t max_elapsed_ns, uint64_t *result);
int32_t knytos_console_write(const void *buffer, size_t length);
enum { KNYTOS_LOG_EVENT_TRACE = 1, KNYTOS_LOG_EVENT_DEBUG = 2, KNYTOS_LOG_EVENT_INFO = 3,
       KNYTOS_LOG_EVENT_WARN = 4, KNYTOS_LOG_EVENT_ERROR = 5, KNYTOS_LOG_EVENT_FATAL = 6 };
/* One synchronous structured console record, all C profiles. The ID is
 * 1..48 ASCII bytes, same grammar as Rust LogId; body is at most 4096 UTF-8
 * bytes with no control/line-separator characters (NULL permits empty body).
 * No terminating NUL is required. Rejection emits nothing and preserves flag.
 * OK commits flag=0 or 1 (marked truncation within the 256-byte payload), not
 * a delivery/durability acknowledgement. Inputs remain borrowed throughout;
 * the aligned writable flag is disjoint from them. No allocation or RPC. */
int32_t knytos_log_event(uint32_t level, const void *id, size_t id_length,
                        const void *body, size_t body_length, uint32_t *truncated);
void knytos_console_flush(void);
/* Sole reactor of launch CQ zero. -1 waits indefinitely; >=0 is milliseconds.
 * Readiness is a hint, not completion or ownership transfer. */
int32_t knytos_event_wait(int64_t timeout_ms);
void knytos_event_signal(void);
/* Read the authenticated lifecycle request and mark it seen when present. */
bool knytos_shutdown_requested(void);
enum knytos_shutdown_reason {
    KNYTOS_SHUTDOWN_DEPLOYMENT_RETIRED = 1,
    KNYTOS_SHUTDOWN_NODE_SHUTDOWN = 2
};
struct knytos_shutdown_request {
    uint32_t reason;
    uint32_t reserved;
    uint64_t deadline_ms;
};
/* Copy one authenticated request and mark it seen. The original absolute
 * deadline uses the kernel monotonic millisecond epoch; it is never rebased.
 * OK fills all fields, including reserved=0. UNAVAILABLE leaves output intact.
 * Null/misaligned output returns INVALID without observing launch state.
 * Other pointer validity is the caller's responsibility. Unknown reason codes
 * remain explicit. This view grants no completion or resource-release authority. */
int32_t knytos_shutdown_request(struct knytos_shutdown_request *result);
/* A later authenticated transition may change the reason/shorten the deadline.
 * Retain the earliest budget; this copy is not a request-epoch or atomic-snapshot
 * protocol beyond the runtime lifecycle view. */
/* Call from startup after exact worker joins and external resource disposal.
 * Runs finalizers and C heap cleanup before acknowledging a pending request. */
#ifdef __cplusplus
[[noreturn]] void knytos_shutdown_complete(void);
#else
_Noreturn void knytos_shutdown_complete(void);
#endif
int32_t knytos_allocation_stats(struct knytos_allocation_stats *result);
struct knytos_abi_pair knytos_abi_transform(struct knytos_abi_pair value, uint64_t delta);
/* Ordinary C pointer validity applies. No kernel capability is exposed. */
#ifdef __cplusplus
}
#endif
#endif
