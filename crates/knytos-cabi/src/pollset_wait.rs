//! Shared wait policy; callbacks borrow the actual source owner and deadline.
use crate::{
    DEADLINE,
    OK,
};

pub(crate) const INTERRUPTED: i32 = 13;

/// Startup-only, scoped to the pollset. Even a later, more generous
/// publication or caller cannot undo a shortened drain deadline.
#[derive(Default)]
pub(crate) struct DrainBudget(core::cell::Cell<Option<u64>>);

impl DrainBudget {
    pub(crate) fn remaining(
        &self,
        caller_limit: u64,
        published: Option<u64>,
        (ticks, hz): (u64, u64),
    ) -> Result<u64, i32> {
        let deadline = published
            .ok_or(crate::UNAVAILABLE)?
            .min(caller_limit)
            .min(self.0.get().unwrap_or(u64::MAX));
        self.0.set(Some(deadline));
        if hz == 0 {
            return Err(crate::INVALID);
        }
        // Floor elapsed milliseconds, rounding only the remaining wait up.
        let now = u128::from(ticks) * 1000 / u128::from(hz);
        if now >= u128::from(deadline) {
            return Err(crate::SHUTDOWN);
        }
        Ok(deadline - now as u64)
    }
}

pub(crate) fn run<T>(
    mut observe: impl FnMut() -> Result<Option<T>, i32>,
    interrupted: impl Fn() -> bool,
    mut remaining: impl FnMut() -> Option<u64>,
    mut wait: impl FnMut(Option<u64>) -> i32,
) -> Result<T, i32> {
    loop {
        if let Some(result) = observe()? {
            return Ok(result);
        }
        if interrupted() {
            return Err(INTERRUPTED);
        }
        let budget = remaining();
        if budget == Some(0) {
            // Completion may race with the clock sample. Observe through the
            // same owner once more before classifying deadline expiration.
            return observe()?.ok_or(DEADLINE);
        }
        match wait(budget) {
            OK | DEADLINE => (),
            error => return Err(error),
        }
    }
}

#[cfg(test)]
mod tests {
    use std::collections::VecDeque;

    use super::*;
    use crate::WAIT_REJECTED;

    #[test]
    fn drain_requires_publication_and_retains_the_earliest_limit() {
        let drain = DrainBudget::default();
        assert_eq!(drain.remaining(0, None, (1, 1000)), Err(crate::UNAVAILABLE));
        assert_eq!(drain.remaining(90, Some(100), (10, 1000)), Ok(80));
        assert_eq!(drain.remaining(110, Some(100), (20, 1000)), Ok(70));
        assert_eq!(drain.remaining(110, Some(50), (30, 1000)), Ok(20));
        assert_eq!(drain.remaining(110, None, (40, 1000)), Err(crate::UNAVAILABLE));
        assert_eq!(drain.remaining(110, Some(120), (49, 1000)), Ok(1));
        assert_eq!(drain.remaining(110, Some(120), (50, 1000)), Err(crate::SHUTDOWN));
    }

    #[test]
    fn drain_handles_counter_boundaries_without_rebasing() {
        let drain = DrainBudget::default();
        let limit = u64::MAX;
        assert_eq!(drain.remaining(limit, Some(limit), (0, 0)), Err(crate::INVALID));
        assert_eq!(drain.remaining(limit, Some(limit), (limit, limit)), Ok(limit - 1000));
        assert_eq!(drain.remaining(limit, Some(limit), (limit, 1)), Err(crate::SHUTDOWN));
        let drain = DrainBudget::default();
        assert_eq!(drain.remaining(1, Some(1), (2, 3000)), Ok(1));
        assert_eq!(drain.remaining(1, Some(1), (3, 3000)), Err(crate::SHUTDOWN));
        assert_eq!(drain.remaining(1, Some(0), (0, 3000)), Err(crate::SHUTDOWN));
    }

    #[test]
    fn shortened_shutdown_after_hint_stops_before_consuming_a_source() {
        let drain = DrainBudget::default();
        let mut observations = 0;
        let mut waits = 0;
        let result = run::<()>(
            || {
                observations += 1;
                let limit = if observations == 1 {
                    100
                } else {
                    20
                };
                drain.remaining(100, Some(limit), (20, 1000))?;
                assert_eq!(observations, 1);
                Ok(None)
            },
            || false,
            || None,
            |_| {
                waits += 1;
                assert_eq!(drain.remaining(100, Some(90), (20, 1000)), Ok(70));
                OK
            },
        );
        assert_eq!(result, Err(crate::SHUTDOWN));
        assert_eq!((observations, waits), (2, 1));
    }

    #[test]
    fn hints_and_early_deadline_wakes_use_the_same_remaining_budget() {
        let mut observations = VecDeque::from([Ok(None), Ok(None), Ok(None), Ok(Some(41))]);
        let mut budgets = VecDeque::from([Some(50), Some(20), Some(0)]);
        let mut wakes = VecDeque::from([OK, DEADLINE]);
        let mut requested = Vec::new();
        assert_eq!(
            run(
                || observations.pop_front().unwrap(),
                || false,
                || budgets.pop_front().unwrap(),
                |budget| {
                    requested.push(budget);
                    wakes.pop_front().unwrap()
                }
            ),
            Ok(41)
        );
        assert_eq!(requested, [Some(50), Some(20)]);
        assert!(observations.is_empty() && budgets.is_empty() && wakes.is_empty());
    }

    #[test]
    fn wait_admission_rejection_is_distinct_and_does_not_reobserve_or_replay() {
        let mut observations = 0;
        assert_eq!(
            run::<()>(
                || {
                    observations += 1;
                    Ok(None)
                },
                || false,
                || Some(50),
                |budget| {
                    assert_eq!(budget, Some(50));
                    WAIT_REJECTED
                }
            ),
            Err(WAIT_REJECTED)
        );
        assert_eq!(observations, 1);
    }

    #[test]
    fn interrupt_deadline_and_real_ready_remain_distinct() {
        assert_eq!(
            run::<()>(|| Ok(None), || true, || panic!("interrupt must not wait"), |_| panic!()),
            Err(INTERRUPTED)
        );
        assert_eq!(
            run::<()>(
                || Ok(None),
                || false,
                || Some(0),
                |_| panic!("expired budget must not wait")
            ),
            Err(DEADLINE)
        );
        assert_eq!(run(|| Ok(Some(7)), || true, || panic!(), |_| panic!()), Ok(7));
    }
}
