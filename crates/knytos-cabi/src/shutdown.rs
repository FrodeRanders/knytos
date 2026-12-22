//! Copied lifecycle metadata. This view grants no completion or release authority.
use crate::{
    INVALID,
    OK,
    UNAVAILABLE,
};

#[repr(C)]
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct ShutdownRequest {
    pub reason: u32,
    pub reserved: u32,
    pub deadline_ms: u64,
}

/// Finalizers and heap cleanup consume the same absolute shutdown budget.
pub(crate) fn within_budget(original: u64, current: Option<u64>, (ticks, hz): (u64, u64)) -> bool {
    current.is_some_and(|latest| {
        u128::from(ticks) * 1000 < u128::from(original.min(latest)) * u128::from(hz)
    })
}

/// Validate destination shape before observing (and marking) launch state.
///
/// # Safety
/// A nonnull aligned destination must point to writable caller-owned storage.
pub(crate) unsafe fn copy_request(
    result: *mut ShutdownRequest,
    observe: impl FnOnce() -> Option<knytos_rt::ShutdownRequest>,
) -> i32 {
    if result.is_null() || !result.is_aligned() {
        return INVALID;
    }
    let Some(request) = observe() else {
        return UNAVAILABLE;
    };
    let reason = match request.reason {
        knytos_rt::ShutdownReason::DeploymentRetired => {
            knytos_launch::lifecycle::REASON_DEPLOYMENT_RETIRED
        }
        knytos_rt::ShutdownReason::NodeShutdown => knytos_launch::lifecycle::REASON_NODE_SHUTDOWN,
        knytos_rt::ShutdownReason::Unknown(raw) => raw,
    };
    // SAFETY: the C caller retains writable storage for this synchronous copy.
    unsafe {
        result.write(ShutdownRequest {
            reason,
            reserved: 0,
            deadline_ms: request.deadline_ms,
        })
    };
    OK
}

#[cfg(test)]
mod tests {
    #[test]
    fn final_ack_requires_a_live_unexpired_request() {
        use super::within_budget;
        assert!(within_budget(10, Some(9), (26, 3000)));
        assert!(!within_budget(10, Some(9), (27, 3000)));
        assert!(!within_budget(10, Some(11), (30, 3000)));
        assert!(!within_budget(10, None, (1, 1000)));
        assert!(!within_budget(10, Some(10), (0, 0)));
        assert!(within_budget(u64::MAX, Some(u64::MAX), (u64::MAX, u64::MAX)));
    }

    use super::*;

    fn sentinel() -> ShutdownRequest {
        ShutdownRequest {
            reason: 17,
            reserved: 19,
            deadline_ms: 23,
        }
    }

    #[test]
    fn c_layout_has_no_implicit_padding() {
        assert_eq!(core::mem::size_of::<ShutdownRequest>(), 16);
        assert_eq!(core::mem::align_of::<ShutdownRequest>(), 8);
        assert_eq!(core::mem::offset_of!(ShutdownRequest, reserved), 4);
        assert_eq!(core::mem::offset_of!(ShutdownRequest, deadline_ms), 8);
    }

    #[test]
    fn invalid_destinations_do_not_observe_or_mark_a_request() {
        let observe =
            || -> Option<knytos_rt::ShutdownRequest> { panic!("observed invalid output") };
        assert_eq!(unsafe { copy_request(core::ptr::null_mut(), observe) }, INVALID);
        let mut storage = [0u64; 3];
        let misaligned = storage.as_mut_ptr().cast::<u8>().wrapping_add(1).cast();
        assert_eq!(unsafe { copy_request(misaligned, observe) }, INVALID);
        assert_eq!(storage, [0; 3]);
    }

    #[test]
    fn absence_preserves_the_complete_output() {
        let mut output = sentinel();
        assert_eq!(unsafe { copy_request(&mut output, || None) }, UNAVAILABLE);
        assert_eq!(output, sentinel());
    }

    #[test]
    fn reasons_and_original_deadlines_survive_repeated_observation() {
        use knytos_rt::ShutdownReason;
        for (reason, raw) in [
            (ShutdownReason::DeploymentRetired, 1),
            (ShutdownReason::NodeShutdown, 2),
            (ShutdownReason::Unknown(0), 0),
            (ShutdownReason::Unknown(u32::MAX), u32::MAX),
        ] {
            for deadline_ms in [0, 7, u64::MAX] {
                let request = knytos_rt::ShutdownRequest {
                    reason,
                    deadline_ms,
                };
                let mut output = sentinel();
                let mut reads = 0;
                for _ in 0..2 {
                    assert_eq!(
                        unsafe {
                            copy_request(&mut output, || {
                                reads += 1;
                                Some(request)
                            })
                        },
                        OK
                    );
                    assert_eq!(
                        output,
                        ShutdownRequest {
                            reason: raw,
                            reserved: 0,
                            deadline_ms
                        }
                    );
                }
                assert_eq!(reads, 2);
            }
        }
    }
}
