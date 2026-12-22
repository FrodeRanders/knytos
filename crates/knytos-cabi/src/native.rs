use core::{
    ptr,
    sync::atomic::{
        AtomicBool,
        AtomicUsize,
        Ordering,
    },
};

use lock_api::Mutex;

use super::*;

#[global_allocator]
static HEAP: knytos_rt::HeapLock = knytos_rt::heap();
static EXITING: AtomicBool = AtomicBool::new(false);
static ENTRY_SP: AtomicUsize = AtomicUsize::new(0);
static LOW_SP: AtomicUsize = AtomicUsize::new(usize::MAX);
#[cfg(feature = "native-workers")]
static REACTOR_WAITING: AtomicBool = AtomicBool::new(false);

#[cfg(feature = "native-workers")]
use crate::reactor::ReactorLease;

#[cfg(feature = "native-workers")]
pub(crate) fn claim_reactor() -> Option<ReactorLease<'static>> {
    ReactorLease::claim(&REACTOR_WAITING)
}

struct Console {
    bytes: [u8; 256],
    length: usize,
}
static CONSOLE: Mutex<knytos_rt::CountingMutex, Console> = Mutex::new(Console {
    bytes: [0; 256],
    length: 0,
});

unsafe extern "C" {
    fn knytos_c_main(argc: i32, argv: *mut *mut u8, envp: *mut *mut u8) -> i32;
    fn knytos_c_set_environ(envp: *mut *mut u8);
    fn exit(status: i32) -> !;
    // Linker boundaries may alias when an array is empty. Zero-sized symbols
    // prevent the optimizer assuming distinct nonzero Rust static objects.
    static __init_array_start: [u8; 0];
    static __init_array_end: [u8; 0];
    static __fini_array_start: [u8; 0];
    static __fini_array_end: [u8; 0];
}

#[panic_handler]
fn panic(info: &core::panic::PanicInfo<'_>) -> ! {
    knytos_rt::logln!("[c-runtime] panic: {}", info);
    knytos_rt::domain_abort()
}

fn sample_stack() {
    #[cfg(feature = "native-workers")]
    if !crate::workers::is_main() {
        return;
    }
    #[cfg(target_arch = "aarch64")]
    {
        let sp: usize;
        unsafe {
            core::arch::asm!("mov {}, sp", out(reg) sp, options(nomem, nostack, preserves_flags));
        }
        LOW_SP.fetch_min(sp, Ordering::Relaxed);
    }
}

/// The generated linker script provides aligned arrays of valid C functions.
unsafe fn callbacks(
    start: *const unsafe extern "C" fn(),
    end: *const unsafe extern "C" fn(),
    reverse: bool,
) {
    let bytes = (end as usize).checked_sub(start as usize).expect("reversed C init array");
    assert!(bytes.is_multiple_of(core::mem::size_of::<unsafe extern "C" fn()>()));
    let functions = unsafe {
        core::slice::from_raw_parts(start, bytes / core::mem::size_of::<unsafe extern "C" fn()>())
    };
    if reverse {
        for callback in functions.iter().rev() {
            unsafe { callback() };
        }
    } else {
        for callback in functions {
            unsafe { callback() };
        }
    }
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".text._start")]
pub extern "C" fn _start() -> ! {
    knytos_rt::run_main(run)
}

fn run(_context: knytos_rt::Context) -> ! {
    #[cfg(feature = "native-workers")]
    crate::workers::initialize(&_context);
    sample_stack();
    ENTRY_SP.store(LOW_SP.load(Ordering::Relaxed), Ordering::Relaxed);
    // No owned launch capability is adopted. argc/argv storage belongs to this
    // startup frame, contains no heap allocation and lasts until termination.
    let mut program = *b"knytos-c\0";
    let mut argv = [program.as_mut_ptr(), ptr::null_mut()];
    let mut empty_environment = [ptr::null_mut()];
    let envp = crate::environment::initialize(&_context, &mut empty_environment).unwrap_or_else(
        |status| {
            knytos_rt::log_event!(
                knytos_rt::log::Level::Error,
                "c.runtime",
                "[c-runtime] invalid or unavailable startup environment status={}",
                status
            );
            knytos_rt::domain_abort();
        },
    );
    unsafe {
        knytos_c_set_environ(envp);
    }
    unsafe {
        callbacks(
            ptr::addr_of!(__init_array_start).cast(),
            ptr::addr_of!(__init_array_end).cast(),
            false,
        );
        let status = knytos_c_main(1, argv.as_mut_ptr(), envp);
        exit(status)
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_console_write(bytes: *const u8, length: usize) -> i32 {
    sample_stack();
    if (bytes.is_null() && length != 0) || length > 65536 {
        return INVALID;
    }
    if length == 0 {
        return OK;
    }
    // SAFETY: C supplies a valid readable buffer for the call's duration.
    let input = unsafe { core::slice::from_raw_parts(bytes, length) };
    let mut console = CONSOLE.lock();
    for &byte in input {
        if byte == b'\n' {
            flush(&mut console);
            continue;
        }
        let index = console.length;
        console.bytes[index] = byte;
        console.length += 1;
        if console.length == console.bytes.len() {
            flush(&mut console);
        }
    }
    OK
}

fn flush(console: &mut Console) {
    if console.length != 0 {
        // Logging owns no closeable capability. The fixed console buffer stays
        // borrowed through this synchronous logging syscall.
        knytos_rt::abi::el0_log_str(console.bytes.as_ptr(), console.length);
        console.length = 0;
    }
}

/// # Safety
/// For accepted lengths, retain readable inputs and a writable aligned flag
/// through this synchronous call. The flag must be disjoint from both inputs.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_log_event(
    level: u32,
    id: *const u8,
    id_length: usize,
    body: *const u8,
    body_length: usize,
    truncated: *mut u32,
) -> i32 {
    sample_stack();
    if id.is_null()
        || id_length == 0
        || id_length > 48
        || truncated.is_null()
        || body_length > crate::logging::MAX_MESSAGE
        || (body.is_null() && body_length != 0)
    {
        return INVALID;
    }
    let id = unsafe { core::slice::from_raw_parts(id, id_length) };
    let body = if body_length == 0 {
        &[]
    } else {
        unsafe { core::slice::from_raw_parts(body, body_length) }
    };
    let Some((level, id, body)) = crate::logging::parse(level, id, body) else {
        return INVALID;
    };
    let lost = knytos_rt::log::event(level, id, format_args!("{body}"));
    unsafe { truncated.write(u32::from(lost)) };
    OK
}

/// # Safety
/// `bytes` must be readable for `length` bytes throughout this call.
#[cfg(feature = "service-worker")]
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_atomvm_log(level: u32, bytes: *const u8, length: usize) -> i32 {
    sample_stack();
    // Reserve room for the longest level prefix in the 256-byte EL0 record.
    const MAX_MESSAGE: usize = 256 - "[atomvm warning] ".len();
    if bytes.is_null() || length > MAX_MESSAGE {
        return INVALID;
    }
    let level = match level {
        0 => "debug",
        1 => "info",
        2 => "warning",
        3 => "error",
        _ => return INVALID,
    };
    let bytes = unsafe { core::slice::from_raw_parts(bytes, length) };
    let Ok(message) = core::str::from_utf8(bytes) else {
        return INVALID;
    };
    if message.chars().any(|ch| ch.is_control() || matches!(ch, '\u{2028}' | '\u{2029}')) {
        return INVALID;
    }
    knytos_rt::logln!("[atomvm {}] {}", level, message);
    OK
}

/// Single-threaded C reactor borrows launch CQ zero. No resource is adopted.
#[unsafe(no_mangle)]
pub extern "C" fn knytos_event_wait(timeout_ms: i64) -> i32 {
    #[cfg(feature = "native-workers")]
    if !crate::workers::is_main() {
        return INVALID;
    }
    wait_for_event(timeout_ms)
}

/// Electing a reactor is the caller's responsibility. Reject an overlapping
/// borrow of the shared CQ zero cursor, even from the startup-only API.
#[cfg(feature = "native-workers")]
#[unsafe(no_mangle)]
pub extern "C" fn knytos_worker_event_wait(timeout_ms: i64) -> i32 {
    if crate::workers::participant().is_none() {
        return INVALID;
    }
    wait_for_event(timeout_ms)
}

fn wait_for_event(timeout_ms: i64) -> i32 {
    let timeout = match timeout_ms {
        -1 => None,
        0.. => Some(timeout_ms as u64),
        _ => return INVALID,
    };
    #[cfg(feature = "native-workers")]
    {
        let Some(_lease) = claim_reactor() else {
            return BUSY;
        };
        wait_on_queue(timeout, 0)
    }
    #[cfg(not(feature = "native-workers"))]
    wait_on_queue(timeout, 0)
}

/// Observe the authenticated lifecycle request at an application checkpoint.
#[unsafe(no_mangle)]
pub extern "C" fn knytos_shutdown_requested() -> bool {
    knytos_rt::Context.lifecycle().shutdown_requested().is_some()
}

/// Copy the authenticated request without transferring completion authority.
///
/// # Safety
/// `result` must be null or point to writable caller-owned request storage.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_shutdown_request(
    result: *mut crate::shutdown::ShutdownRequest,
) -> i32 {
    // SAFETY: the C caller supplies this synchronous output borrow.
    unsafe {
        crate::shutdown::copy_request(result, || {
            knytos_rt::Context.lifecycle().shutdown_requested()
        })
    }
}

pub(crate) fn wait_on_queue(timeout: Option<u64>, queue: u32) -> i32 {
    #[cfg(feature = "native-workers")]
    let check_shutdown = queue == 0 || !crate::workers::reactor_owns_shutdown();
    #[cfg(not(feature = "native-workers"))]
    let check_shutdown = true;
    if check_shutdown && knytos_shutdown_requested() {
        return SHUTDOWN;
    }
    let result = wait_queue_status(timeout, queue);
    if check_shutdown && knytos_shutdown_requested() {
        return SHUTDOWN;
    }
    result
}

// The pollset drain checks authenticated lifecycle and the remaining budget
// itself. All ordinary waits retain their pre/post shutdown checks above.
pub(super) fn wait_queue_status(timeout: Option<u64>, queue: u32) -> i32 {
    match knytos_rt::cq::wait(timeout, queue) {
        Ok(knytos_rt::cq::WaitOutcome::Ready) => OK,
        Ok(knytos_rt::cq::WaitOutcome::Deadline) => DEADLINE,
        Err(knytos_rt::cq::WaitError::AdmissionRejected) => WAIT_REJECTED,
        Err(_) => INVALID,
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn knytos_event_signal() {
    // CQ access has no closeable owner; the kernel retains a work generation
    // even if the sole reactor has not entered its wait yet.
    knytos_rt::abi::cq_wake(0);
}

#[unsafe(no_mangle)]
pub extern "C" fn knytos_console_flush() {
    flush(&mut CONSOLE.lock());
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_clock_monotonic_ns(output: *mut u64) -> i32 {
    sample_stack();
    if output.is_null() || !(output as usize).is_multiple_of(8) {
        return INVALID;
    }
    let (ticks, frequency) = knytos_rt::abi::monotonic_clock();
    match counter_nanoseconds(ticks, frequency) {
        Ok(value) => {
            unsafe { output.write(value) };
            OK
        }
        Err(status) => status,
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_clock_realtime_ns(output: *mut u64) -> i32 {
    if output.is_null() || !(output as usize).is_multiple_of(8) {
        INVALID
    } else {
        #[cfg(feature = "service-worker")]
        {
            match crate::service_worker::realtime_sample() {
                Ok(value) => {
                    unsafe { output.write(value.utc_ns) };
                    OK
                }
                Err(status) => status,
            }
        }
        #[cfg(not(feature = "service-worker"))]
        {
            UNAVAILABLE
        }
    }
}

/// # Safety
/// `output` is writable aligned storage for one complete RealtimeSample.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_clock_realtime_sample(output: *mut RealtimeSample) -> i32 {
    if output.is_null()
        || !(output as usize).is_multiple_of(core::mem::align_of::<RealtimeSample>())
    {
        return INVALID;
    }
    #[cfg(feature = "service-worker")]
    {
        match crate::service_worker::realtime_sample() {
            Ok(value) => {
                unsafe { output.write(value) };
                OK
            }
            Err(status) => status,
        }
    }
    #[cfg(not(feature = "service-worker"))]
    {
        UNAVAILABLE
    }
}

/// # Safety
/// `sample` is an aligned, initialized sample kept immutable for this call.
/// `output` is writable aligned u64 storage, disjoint from `sample`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn knytos_clock_sample_project_ns(
    sample: *const RealtimeSample,
    max_elapsed_ns: u64,
    output: *mut u64,
) -> i32 {
    if sample.is_null()
        || !(sample as usize).is_multiple_of(core::mem::align_of::<RealtimeSample>())
        || output.is_null()
        || !(output as usize).is_multiple_of(8)
    {
        return INVALID;
    }
    // Copy before the scalar query. This borrows no capability, retains no
    // input pointer and neither publishes nor refreshes a shared sample.
    let sample = unsafe { sample.read() };
    let (ticks, frequency) = knytos_rt::abi::monotonic_clock();
    match sample.project(ticks, frequency, max_elapsed_ns) {
        Ok(value) => {
            unsafe { output.write(value) };
            OK
        }
        Err(status) => status,
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn knytos_c_abort() -> ! {
    knytos_console_flush();
    knytos_rt::log_event!(knytos_rt::log::Level::Error, "c.runtime", "[c-runtime] abort");
    knytos_rt::domain_abort()
}

#[unsafe(no_mangle)]
pub extern "C" fn knytos_c_terminate(status: i32, run_finalizers: i32) -> ! {
    terminate(status, run_finalizers != 0, None)
}

/// The caller has stopped application work and disposed of any external
/// resources. This consumes the startup thread after C terminal cleanup.
#[unsafe(no_mangle)]
pub extern "C" fn knytos_shutdown_complete() -> ! {
    let Some(request) = knytos_rt::Context.lifecycle().shutdown_requested() else {
        knytos_rt::logln!("[c-runtime] shutdown completion without a request");
        knytos_c_abort();
    };
    terminate(0, true, Some(request))
}

fn terminate(status: i32, run_finalizers: bool, shutdown: Option<knytos_rt::ShutdownRequest>) -> ! {
    #[cfg(feature = "native-workers")]
    crate::workers::require_joined();
    if EXITING.swap(true, Ordering::AcqRel) {
        knytos_c_abort();
    }
    sample_stack();
    if run_finalizers {
        unsafe {
            callbacks(
                ptr::addr_of!(__fini_array_start).cast(),
                ptr::addr_of!(__fini_array_end).cast(),
                true,
            )
        };
    }
    knytos_console_flush();
    #[cfg(feature = "native-workers")]
    crate::pollset::require_closed();
    let stats = ALLOCATIONS.stats();
    // The worker profile checks join receipts before reaching this boundary.
    // No asynchronous operation or external resource token exposes C bytes.
    unsafe { ALLOCATIONS.release_all() };
    let remaining = ALLOCATIONS.stats();
    assert_eq!(remaining.blocks, 0);
    let peak: u64 = unsafe { knytos_rt::config::read(knytos_launch::heap_status::PEAK_OFFSET) };
    knytos_rt::log_event!(
        knytos_rt::log::Level::Info,
        "c.runtime",
        "[c-runtime] exit={} released_blocks={} remaining_blocks={} heap_peak={} sampled_stack={}",
        status,
        stats.blocks,
        remaining.blocks,
        peak,
        ENTRY_SP.load(Ordering::Relaxed).saturating_sub(LOW_SP.load(Ordering::Relaxed))
    );
    if status != 0 {
        knytos_rt::domain_abort();
    }
    if let Some(request) = shutdown {
        let current = knytos_rt::Context.lifecycle().shutdown_requested();
        if !crate::shutdown::within_budget(
            request.deadline_ms,
            current.map(|view| view.deadline_ms),
            knytos_rt::abi::monotonic_clock(),
        ) {
            knytos_rt::logln!("[c-runtime] shutdown budget lost before acknowledgement");
            knytos_rt::domain_abort();
        }
        request.complete();
    }
    // All local C allocations are released; no remote owner is bypassed.
    unsafe { knytos_rt::abi::thread_exit() }
}
