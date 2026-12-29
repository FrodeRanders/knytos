//! # ARM Generic Timer
//!
//! The ARM Generic Timer provides a per-core, always-on system counter plus a
//! set of per-core timers. We use:
//! - `CNTFRQ_EL0`: the frequency of the system counter in Hz (timestamp source).
//! - `CNTVCT_EL0`: the current virtual counter value (our monotonic timestamp).
//! - The EL1 virtual timer (`CNTV_CTL_EL0`, `CNTV_CVAL_EL0`, `CNTV_TVAL_EL0`) as the per-LP
//!   interrupt source. It raises its GTDT-advertised PPI when `CNTVCT_EL0 >= CNTV_CVAL_EL0`.
//!
//! The virtual timer is used in preference to the EL1 physical timer (`CNTP_*`)
//! because hypervisors such as Apple's HVF only expose the virtual timer to a
//! guest and trap physical-timer register accesses (which appear as an
//! "unknown reason" synchronous exception). The virtual timer behaves
//! identically under emulated (TCG) execution, so this works in both cases.
//!
//! See the ARM Architecture Reference Manual (ARM ARM), chapter D12 "The
//! Generic Timer in AArch64 state".

use alloc::{
    sync::Arc,
    vec::Vec,
};
use core::arch::asm;

use spin::{
    Once,
    lazylock::LazyLock,
};

use crate::{
    cpu::{
        isa::{
            interface::timers::{
                LpTimerError,
                LpTimerIfce,
                bootstrap::BootTimer,
            },
            lp::ops::get_lp_id,
        },
        multiprocessor::{
            get_lp_count,
            spin::mutex::Mutex,
        },
    },
    klib::time::duration::ExtDuration,
};

pub type LpTimer = ArmGenericTimer;

/// `CNTV_CTL_EL0` ENABLE bit: enables the timer.
const CNTV_CTL_ENABLE: u64 = 1 << 0;
/// `CNTV_CTL_EL0` IMASK bit: when set, the timer interrupt is masked.
const CNTV_CTL_IMASK: u64 = 1 << 1;

/// The frequency of the system counter in Hz, read from `CNTFRQ_EL0`. This is a
/// fixed, firmware-programmed value that is identical on every core.
pub static TIMER_FREQUENCY_HZ: LazyLock<u64> = LazyLock::new(|| {
    let frequency = read_cntfrq();
    crate::environment::arm_timer::counter_period_ps(frequency).expect("invalid CNTFRQ_EL0");
    frequency
});

/// The period of a single system counter tick.
pub static TIMER_CYCLE_PERIOD: LazyLock<ExtDuration> = LazyLock::new(|| {
    let ps = crate::environment::arm_timer::counter_period_ps(*TIMER_FREQUENCY_HZ)
        .expect("invalid captured timer frequency");
    ExtDuration::from_picos(ps)
});

static TIMER_DESCRIPTION: Once<crate::environment::arm_timer::Description> = Once::new();

pub(crate) fn interrupt_id() -> u32 {
    TIMER_DESCRIPTION.get().expect("GTDT was not captured on BSP").intid
}

static GENERIC_TIMERS: Once<Vec<BootTimer<ArmGenericTimer>>> = Once::new();

/// Read the system counter frequency (`CNTFRQ_EL0`) in Hz.
fn read_cntfrq() -> u64 {
    let freq: u64;
    unsafe {
        asm!("mrs {}, cntfrq_el0", out(reg) freq, options(nomem, nostack, preserves_flags));
    }
    freq
}

/// Read the virtual counter (`CNTVCT_EL0`). An `isb` is issued first because the
/// architecture permits the counter read to be reordered; the barrier ensures we
/// observe an up-to-date value.
#[inline]
fn read_cntvct() -> u64 {
    let count: u64;
    unsafe {
        asm!(
            "isb",
            "mrs {}, cntvct_el0",
            out(reg) count,
            options(nomem, nostack)
        );
    }
    count
}

#[inline]
fn read_cntv_ctl() -> u64 {
    let ctl: u64;
    unsafe {
        asm!("mrs {}, cntv_ctl_el0", out(reg) ctl, options(nomem, nostack, preserves_flags));
    }
    ctl
}

#[inline]
fn write_cntv_ctl(ctl: u64) {
    unsafe {
        // Timer control is followed by WFI in the idle path and by interrupt
        // unmasking in ordinary thread context.  The MSR alone is not a
        // context-synchronizing operation: without the ISB, either subsequent
        // action may be observed before the comparator enable/disable takes
        // effect, occasionally leaving a queued sleep with no useful wakeup.
        asm!(
            "msr cntv_ctl_el0, {}",
            "isb",
            in(reg) ctl,
            options(nomem, nostack, preserves_flags)
        );
    }
}

#[inline]
fn write_cntv_cval(cval: u64) {
    unsafe {
        asm!("msr cntv_cval_el0, {}", in(reg) cval, options(nomem, nostack, preserves_flags));
    }
}

#[derive(Clone, Debug)]
pub struct ArmGenericTimer {
    /// The absolute system-counter value at which the timer should next fire.
    compare_value: <Self as LpTimerIfce>::Timestamp,
    /// The GIC INTID on which this timer's interrupt is delivered. On the ARM
    /// Generic Timer this is fixed by the hardware wiring and cannot be
    /// reprogrammed, so it is retained purely for informational purposes.
    dispatch_num: <Self as LpTimerIfce>::IntDispatchNum,
}

impl ArmGenericTimer {
    fn prepared() -> Self {
        Self {
            compare_value: 0,
            dispatch_num: interrupt_id(),
        }
    }

    fn initialize_local(&mut self) {
        // Ensure the timer starts disabled but with its interrupt unmasked, so
        // that arming it later (by programming CNTV_CVAL and setting ENABLE) is
        // all that is required to make it fire.
        assert_eq!(read_cntfrq(), *TIMER_FREQUENCY_HZ, "LP counter frequency differs from BSP");
        write_cntv_ctl(0);
    }
}

impl LpTimerIfce for ArmGenericTimer {
    type Divisor = ();
    type IntDispatchNum = u32;
    type TickCount = u64;
    type Timestamp = u64;

    const NAME: &'static str = "ARM Generic Timer (EL1 Virtual)";

    fn prepare_boot_storage() {
        LazyLock::force(&TIMER_CYCLE_PERIOD);
        let description = TIMER_DESCRIPTION.call_once(|| {
            #[cfg(feature = "acpi")]
            {
                let bytes = crate::environment::acpi::sdt::discovery::early_singleton(*b"GTDT")
                    .expect("invalid required GTDT discovery")
                    .expect("required GTDT missing");
                crate::environment::arm_timer::Description::from_gtdt(bytes)
                    .expect("required virtual timer description rejected")
            }
            #[cfg(not(feature = "acpi"))]
            panic!("Arm timer requires the implemented ACPI profile")
        });
        crate::logln!(
            "[acpi-gtdt] virtual timer={:?} frequency={} Hz",
            description,
            *TIMER_FREQUENCY_HZ
        );
        GENERIC_TIMERS.call_once(|| {
            (0..get_lp_count()).map(|_| BootTimer::prepare(Self::prepared())).collect()
        });
    }

    fn initialize_local_boot() {
        GENERIC_TIMERS.get().expect("timer backing missing at boot")[get_lp_id() as usize]
            .initialize(Self::initialize_local);
    }

    fn boot_ready() -> bool {
        GENERIC_TIMERS.get().is_some_and(|timers| {
            timers.len() == get_lp_count() as usize && timers.iter().all(BootTimer::ready)
        })
    }

    fn get() -> Arc<Mutex<Self>> {
        GENERIC_TIMERS.get().expect("timer backing missing at boot")[get_lp_id() as usize].get()
    }

    fn now() -> Self::Timestamp {
        read_cntvct()
    }

    fn get_ts_cycle_period() -> ExtDuration {
        *TIMER_CYCLE_PERIOD
    }

    fn get_int_resolution(&self) -> Result<ExtDuration, LpTimerError> {
        Ok(*TIMER_CYCLE_PERIOD)
    }

    /// The ARM Generic Timer has no programmable prescaler/divisor; the counter
    /// runs at the fixed `CNTFRQ_EL0` rate.
    fn set_divisor(&mut self, _divisor: Self::Divisor) -> Result<(), LpTimerError> {
        Err(LpTimerError::DivisorNotSupported)
    }

    fn set_duration(&mut self, duration: ExtDuration) -> Result<(), LpTimerError> {
        let period_ps = TIMER_CYCLE_PERIOD.as_picos();
        let ticks = duration.as_picos() / period_ps
            + if !duration.as_picos().is_multiple_of(period_ps) {
                1
            } else {
                0
            };
        let ticks: u64 = ticks.try_into().map_err(|_| LpTimerError::DurationOutOfRange)?;
        self.compare_value =
            Self::now().checked_add(ticks).ok_or(LpTimerError::DurationOutOfRange)?;
        Ok(())
    }

    fn set_deadline(&mut self, deadline: Self::Timestamp) -> Result<(), LpTimerError> {
        if deadline < Self::now() {
            return Err(LpTimerError::DeadlinePassed);
        }
        self.compare_value = deadline;
        Ok(())
    }

    fn get_duration(&self) -> Result<ExtDuration, LpTimerError> {
        let now = Self::now();
        let remaining_ticks = self.compare_value.saturating_sub(now);
        Ok(ExtDuration::from_picos(remaining_ticks as u128 * TIMER_CYCLE_PERIOD.as_picos()))
    }

    fn start(&mut self) -> Result<(), LpTimerError> {
        // Program the compare value and enable the timer with its interrupt
        // unmasked.
        write_cntv_cval(self.compare_value);
        let ctl = (read_cntv_ctl() & !CNTV_CTL_IMASK) | CNTV_CTL_ENABLE;
        write_cntv_ctl(ctl);
        Ok(())
    }

    fn stop(&mut self) -> Result<(), LpTimerError> {
        let ctl = read_cntv_ctl() & !CNTV_CTL_ENABLE;
        write_cntv_ctl(ctl);
        Ok(())
    }

    fn reset(&mut self) -> Result<(), LpTimerError> {
        self.start()
    }

    fn get_interrupt_mask(&mut self) -> Result<bool, LpTimerError> {
        Ok(read_cntv_ctl() & CNTV_CTL_IMASK != 0)
    }

    fn set_interrupt_mask(&mut self, mask: bool) -> Result<(), LpTimerError> {
        let mut ctl = read_cntv_ctl();
        if mask {
            ctl |= CNTV_CTL_IMASK;
        } else {
            ctl &= !CNTV_CTL_IMASK;
        }
        write_cntv_ctl(ctl);
        Ok(())
    }

    /// The ARM Generic Timer interrupt is delivered on a fixed, hardware-wired
    /// PPI, so only the captured GTDT dispatch number is accepted.
    fn set_isr_dispatch_number(&mut self, num: Self::IntDispatchNum) -> Result<(), LpTimerError> {
        if !TIMER_DESCRIPTION.get().expect("GTDT not prepared").accepts_dispatch(num) {
            return Err(LpTimerError::DispatchNumberNotSupported);
        }
        debug_assert_eq!(self.dispatch_num, num);
        Ok(())
    }
}
