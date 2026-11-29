//! A failed acquisition must never construct/drop the current holder's lease.
use core::sync::atomic::{
    AtomicBool,
    Ordering,
};

pub(crate) struct ReactorLease<'a>(&'a AtomicBool);

impl<'a> ReactorLease<'a> {
    pub(crate) fn claim(waiting: &'a AtomicBool) -> Option<Self> {
        waiting
            .compare_exchange(false, true, Ordering::Acquire, Ordering::Relaxed)
            .ok()
            .map(|_| Self(waiting))
    }
}

impl Drop for ReactorLease<'_> {
    fn drop(&mut self) {
        self.0.store(false, Ordering::Release);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejected_claim_does_not_release_the_live_holder() {
        let waiting = AtomicBool::new(false);
        let first = ReactorLease::claim(&waiting).unwrap();
        for _ in 0..3 {
            assert!(ReactorLease::claim(&waiting).is_none());
            assert!(waiting.load(Ordering::Acquire));
        }
        drop(first);
        assert!(!waiting.load(Ordering::Acquire));
        let second = ReactorLease::claim(&waiting).unwrap();
        assert!(waiting.load(Ordering::Acquire));
        drop(second);
        assert!(!waiting.load(Ordering::Acquire));
    }
}
