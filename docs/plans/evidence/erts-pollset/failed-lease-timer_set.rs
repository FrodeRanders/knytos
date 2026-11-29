//! Bounded custody of buffer-free timers on the launch default CQ.
use core::sync::atomic::{
    AtomicU64,
    Ordering,
};

use super::{
    Completion,
    CompletionError,
};

// Domain-local source identities never repeat, even across sets or rejected
// submissions. They are not kernel capability handles or completion cookies.
static NEXT_TOKEN: AtomicU64 = AtomicU64::new(1);

fn token_from(counter: &AtomicU64) -> Result<u64, TimerSetError> {
    counter
        .try_update(Ordering::Relaxed, Ordering::Relaxed, |next| next.checked_add(1))
        .map_err(|_| TimerSetError::Exhausted)
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum TimerSetError {
    Full,
    Exhausted,
    Submission(CompletionError),
}

struct Source {
    token: u64,
    completion: Completion,
}

#[derive(Debug, Eq, PartialEq)]
pub struct TimerReady {
    pub token: u64,
    pub result: Result<i64, CompletionError>,
}

/// Eight real timer completions, all published to launch CQ zero. Polling is
/// an observation pass before/after a wait on that producer's CQ, not a wait
/// policy. The caller must serialize CQ-zero consumption with other reactors.
/// Tokens may be copied, but only this set owns accepted operations. Neither
/// a deadline nor a CQ hint removes a source. Successful observation is one-shot.
///
/// Drop cancels and closes remaining buffer-free timers through their owners;
/// invoke it only in ordinary EL0 context without enclosing producer guards.
/// This does not accept IPC loans, detached timers or arbitrary completions.
#[must_use = "dropping a timer set cancels its accepted timers"]
pub struct TimerSet {
    sources: [Option<Source>; Self::CAPACITY],
}

impl Default for TimerSet {
    fn default() -> Self {
        Self::new()
    }
}

impl TimerSet {
    pub const CAPACITY: usize = 8;

    pub const fn new() -> Self {
        Self {
            sources: [const { None }; Self::CAPACITY],
        }
    }

    pub fn len(&self) -> usize {
        self.sources.iter().flatten().count()
    }

    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }

    /// Reserve fixed storage and identity before accepting the timer. A failed
    /// submission publishes no source, preserves existing work and burns only
    /// its never-reusable token. No heap allocation occurs in this set.
    pub fn submit(&mut self, timeout_ms: u64) -> Result<u64, TimerSetError> {
        let slot =
            self.sources.iter_mut().find(|slot| slot.is_none()).ok_or(TimerSetError::Full)?;
        let token = token_from(&NEXT_TOKEN)?;
        let completion = Completion::timer(timeout_ms).map_err(TimerSetError::Submission)?;
        *slot = Some(Source {
            token,
            completion,
        });
        Ok(token)
    }

    /// Observe real terminal state; stale or unrelated CQ entries are never
    /// interpreted as results. A nonterminal observation error retains its
    /// exact owner. Terminal results, including errors, consume only that source.
    pub fn poll(&mut self) -> Result<Option<TimerReady>, CompletionError> {
        for slot in &mut self.sources {
            let Some(source) = slot.as_mut() else {
                continue;
            };
            let result = match source.completion.poll() {
                Ok(None) => continue,
                Ok(Some(result)) => Ok(result),
                Err(error) if source.completion.cap.is_some() => return Err(error),
                Err(error) => Err(error),
            };
            let token = source.token;
            *slot = None;
            return Ok(Some(TimerReady {
                token,
                result,
            }));
        }
        Ok(None)
    }

    /// Remove only this exact token, then cancel/wait/close its actual timer.
    /// Timer cancellation terminates the local producer; this is not a generic
    /// remote cancellation policy or permission to release borrowed buffers.
    pub fn cancel(&mut self, token: u64) -> bool {
        let Some(slot) =
            self.sources.iter_mut().find(|slot| slot.as_ref().is_some_and(|s| s.token == token))
        else {
            return false;
        };
        let source = slot.take();
        drop(source);
        true
    }
}

#[cfg(test)]
mod tests {
    use knytos_syscall::completion_status as status;

    #[test]
    fn token_exhaustion_never_wraps_or_reuses_zero() {
        let counter = AtomicU64::new(u64::MAX - 1);
        assert_eq!(token_from(&counter), Ok(u64::MAX - 1));
        assert_eq!(token_from(&counter), Err(TimerSetError::Exhausted));
        assert_eq!(token_from(&counter), Err(TimerSetError::Exhausted));
        assert_eq!(counter.load(Ordering::Relaxed), u64::MAX);
    }

    use super::*;
    use crate::owned::kernel::{
        self,
        Event,
    };

    #[test]
    fn pending_and_rejected_observation_keep_exact_owner_until_ready() {
        let _guard = kernel::serial();
        kernel::reset();
        kernel::update(|s| {
            s.submit = 91;
            s.poll.extend([
                (status::PENDING_OR_TIMEOUT, 0),
                (status::WAIT_ADMISSION_FAILED, 0),
                (status::READY, 7),
            ]);
        });
        let mut set = TimerSet::new();
        let token = set.submit(100).unwrap();
        assert_eq!(set.poll(), Ok(None));
        assert_eq!(set.poll(), Err(CompletionError::Status(status::WAIT_ADMISSION_FAILED)));
        assert_eq!(set.len(), 1);
        assert!(kernel::events().is_empty());
        assert_eq!(
            set.poll(),
            Ok(Some(TimerReady {
                token,
                result: Ok(7)
            }))
        );
        assert!(!set.cancel(token));
        assert!(set.is_empty());
        assert_eq!(kernel::events(), [Event::CompletionClose(91)]);
    }

    #[test]
    fn cancellation_stale_tokens_and_drop_release_only_original_sources() {
        let _guard = kernel::serial();
        kernel::reset();
        let mut set = TimerSet::new();
        kernel::update(|s| s.submit = 92);
        let old = set.submit(100).unwrap();
        assert!(set.cancel(old));
        kernel::update(|s| s.submit = 93);
        let new = set.submit(100).unwrap();
        assert_ne!(old, new);
        assert!(!set.cancel(old));
        assert!(!set.cancel(0));
        let mut other = TimerSet::new();
        kernel::update(|s| s.submit = 94);
        let other_token = other.submit(100).unwrap();
        assert!(!other.cancel(new));
        assert_ne!(new, other_token);
        drop(set);
        drop(other);
        assert_eq!(
            kernel::events(),
            [
                Event::CompletionCancel(92),
                Event::CompletionWait(92),
                Event::CompletionClose(92),
                Event::CompletionCancel(93),
                Event::CompletionWait(93),
                Event::CompletionClose(93),
                Event::CompletionCancel(94),
                Event::CompletionWait(94),
                Event::CompletionClose(94)
            ]
        );
    }

    #[test]
    fn admission_precedes_acceptance_and_terminal_error_is_not_repolled() {
        let _guard = kernel::serial();
        kernel::reset();
        let mut set = TimerSet::new();
        kernel::update(|s| s.submit = knytos_syscall::COMPLETION_SUBMIT_FAILED);
        assert_eq!(
            set.submit(1),
            Err(TimerSetError::Submission(CompletionError::SubmissionFailed))
        );
        assert!(set.is_empty());
        for cap in 100..108 {
            kernel::update(|s| s.submit = cap);
            set.submit(100).unwrap();
        }
        assert_eq!(set.submit(1), Err(TimerSetError::Full));
        kernel::update(|s| s.poll.push_back((status::INVALID_CAPABILITY, 0)));
        let result = set.poll().unwrap().unwrap();
        assert_eq!(result.result, Err(CompletionError::Status(status::INVALID_CAPABILITY)));
        assert_eq!(set.len(), 7);
        assert!(!set.cancel(result.token));
        drop(set);
        assert_eq!(
            kernel::events().iter().filter(|e| matches!(e, Event::CompletionClose(_))).count(),
            8
        );
    }
}
