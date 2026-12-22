//! Sole default-CQ reactor with complete Rust-owned timer sources.
use core::{
    cell::UnsafeCell,
    mem::{
        align_of,
        size_of,
    },
    sync::atomic::{
        AtomicBool,
        Ordering,
    },
};

use knytos_rt::{
    Context,
    deadline::Deadline,
    owned::{
        TimerSet,
        TimerSetError,
    },
};

use crate::{
    ALLOCATIONS,
    BUSY,
    INVALID,
    OK,
    OVERFLOW,
    UNAVAILABLE,
    WAIT_REJECTED,
    native::{
        claim_reactor,
        wait_on_queue,
    },
    reactor::ReactorLease,
    workers,
};

static LIVE: AtomicBool = AtomicBool::new(false);

/// Only startup accesses `timers`; peer participants borrow `interrupted` only.
/// The C caller retains this object through every producer and waiter borrow.
pub struct PollSet {
    timers: UnsafeCell<TimerSet>,
    interrupted: AtomicBool,
    drain: crate::pollset_wait::DrainBudget,
    _reactor: ReactorLease<'static>,
}

#[repr(C)]
pub struct PollResult {
    token: u64,
    result: i64,
    status: i32,
    reserved: u32,
}

fn aligned<T>(pointer: *const T) -> bool {
    !pointer.is_null() && (pointer as usize).is_multiple_of(align_of::<T>())
}

/// Typed user-heap storage, excluding allocator overhead and kernel records.
#[unsafe(no_mangle)]
pub extern "C" fn knytos_pollset_storage_size() -> usize {
    size_of::<PollSet>()
}

/// # Safety
/// Output is writable aligned pointer storage; on failure it is unchanged.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_pollset_create(output: *mut *mut PollSet) -> i32 {
    if !workers::is_main() || !aligned(output) {
        return INVALID;
    }
    let Some(reactor) = claim_reactor() else {
        return BUSY;
    };
    let pointer =
        ALLOCATIONS.allocate(size_of::<PollSet>(), align_of::<PollSet>()).cast::<PollSet>();
    if pointer.is_null() {
        return UNAVAILABLE;
    }
    unsafe {
        pointer.write(PollSet {
            timers: UnsafeCell::new(TimerSet::new()),
            interrupted: AtomicBool::new(false),
            drain: Default::default(),
            _reactor: reactor,
        });
        output.write(pointer);
    }
    LIVE.store(true, Ordering::Release);
    OK
}

/// # Safety
/// Retain the live object throughout; only startup mutates source custody.
/// Output is aligned writable u64 storage disjoint from the object.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_pollset_timer(
    set: *mut PollSet,
    milliseconds: u64,
    token: *mut u64,
) -> i32 {
    if !workers::is_main() || !aligned(set) || !aligned(token) {
        return INVALID;
    }
    let object = unsafe { &*set };
    match unsafe { &mut *object.timers.get() }.submit(milliseconds) {
        Ok(id) => {
            unsafe { token.write(id) };
            OK
        }
        Err(TimerSetError::Full) => BUSY,
        Err(TimerSetError::Exhausted) => OVERFLOW,
        Err(TimerSetError::Submission(_)) => UNAVAILABLE,
    }
}

/// # Safety
/// Retain the object; startup cancels only this exact source token. Local timer
/// cancellation runs outside any producer guard, with no borrowed C buffer.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_pollset_cancel(set: *mut PollSet, token: u64) -> i32 {
    if !workers::is_main() || !aligned(set) {
        return INVALID;
    }
    if unsafe { &mut *(*set).timers.get() }.cancel(token) {
        OK
    } else {
        INVALID
    }
}

/// # Safety
/// Retain the object through this producer borrow, including exact worker join.
/// Only startup may reset; reset before rechecking sources and entering wait.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_pollset_interrupt(set: *const PollSet, value: u32) -> i32 {
    if !aligned(set)
        || value > 1
        || workers::participant().is_none()
        || (value == 0 && !workers::is_main())
    {
        return INVALID;
    }
    unsafe { &*set }.interrupted.store(value != 0, Ordering::Release);
    if value != 0 {
        knytos_rt::abi::cq_wake(0);
    }
    OK
}

/// # Safety
/// Retain the live object through wait and writable aligned disjoint output.
/// -1 is indefinite and requires an arranged interrupt/lifecycle terminal path.
/// CQ-zero ownership excludes every other ring reader for this object's life.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_pollset_wait(
    set: *mut PollSet,
    timeout_ms: i64,
    output: *mut PollResult,
) -> i32 {
    unsafe { wait(set, timeout_ms, output, None) }
}

/// # Safety
/// Same exclusive startup access and output contract as knytos_pollset_wait.
/// The caller retains the original request and may only shorten its budget.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_pollset_wait_drain(
    set: *mut PollSet,
    timeout_ms: i64,
    deadline_ms: u64,
    output: *mut PollResult,
) -> i32 {
    unsafe { wait(set, timeout_ms, output, Some(deadline_ms)) }
}

unsafe fn wait(
    set: *mut PollSet,
    timeout_ms: i64,
    output: *mut PollResult,
    drain_limit: Option<u64>,
) -> i32 {
    if !workers::is_main() || !aligned(set) || !aligned(output) || timeout_ms < -1 {
        return INVALID;
    }
    let object = unsafe { &*set };
    let timers = unsafe { &mut *object.timers.get() };
    let deadline = (timeout_ms >= 0).then(|| Deadline::after(timeout_ms as u64));
    let layout = Context.completion_queue_layout();
    let remaining_drain = |limit| {
        let published = Context.lifecycle().shutdown_requested().map(|request| request.deadline_ms);
        object.drain.remaining(limit, published, knytos_rt::abi::monotonic_clock())
    };
    let outcome = crate::pollset_wait::run(
        || {
            // Check before consuming a terminal result, including after CQ wakes.
            if let Some(limit) = drain_limit {
                remaining_drain(limit)?;
            }
            // Bounded hint drain. Results always come from the retained owner;
            // stale, cancelled and unrelated entries cannot identify a new token.
            for _ in 0..layout.entries {
                if unsafe { knytos_rt::abi::cq_read(layout.base, layout.entries) }.is_none() {
                    break;
                }
            }
            timers.poll().map_err(|_| WAIT_REJECTED)
        },
        || object.interrupted.load(Ordering::Acquire),
        || deadline.as_ref().map(Deadline::remaining_ms),
        |remaining| {
            let Some(limit) = drain_limit else {
                return wait_on_queue(remaining, 0);
            };
            // Recheck after draining hints. A concurrent lifecycle publication
            // also wakes CQ zero. Never park indefinitely during shutdown.
            match remaining_drain(limit) {
                Ok(ms) => {
                    crate::native::wait_queue_status(Some(ms.min(remaining.unwrap_or(u64::MAX))), 0)
                }
                Err(status) => status,
            }
        },
    );
    match outcome {
        Ok(ready) => {
            let (status, result) = match ready.result {
                Ok(result) => (OK, result),
                Err(_) => (UNAVAILABLE, 0),
            };
            unsafe {
                output.write(PollResult {
                    token: ready.token,
                    result,
                    status,
                    reserved: 0,
                })
            };
            OK
        }
        Err(status) => status,
    }
}

/// # Safety
/// Startup has exclusive lifetime access after every peer borrow/exact join.
/// Consumes the object. Remaining local timers cancel before allocation release.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_pollset_destroy(set: *mut PollSet) -> i32 {
    if !workers::is_main() || !aligned(set) {
        return INVALID;
    }
    unsafe {
        core::ptr::drop_in_place(set);
        ALLOCATIONS.release(set.cast());
    }
    LIVE.store(false, Ordering::Release);
    OK
}

pub(crate) fn require_closed() {
    if LIVE.load(Ordering::Acquire) {
        knytos_rt::log_event!(
            knytos_rt::log::Level::Error,
            "c.runtime",
            "[c-runtime] exit with an unclosed pollset"
        );
        crate::native::knytos_c_abort();
    }
}
