//! Shared wait policy; callbacks borrow the actual source owner and deadline.
use crate::{
    DEADLINE,
    OK,
};

pub(crate) const INTERRUPTED: i32 = 13;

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
