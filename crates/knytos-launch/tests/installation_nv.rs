use std::{
    cell::RefCell,
    rc::Rc,
};

use knytos_launch::trust::installation::{
    CommitOutcome,
    Error,
    ProtectedStore,
    nv::{
        NvAccess,
        NvStore,
        SLOT_LEN,
        Slot,
    },
};

#[derive(Clone)]
struct Io(Rc<RefCell<State>>);
#[derive(Clone)]
struct State {
    counter: u64,
    slots: [Slot; 2],
    calls: usize,
    fail: Option<(usize, bool)>,
    qualified: bool,
    writes: usize,
    increments: usize,
}
impl Io {
    fn new() -> Self {
        Self(Rc::new(RefCell::new(State {
            counter: 41,
            slots: [[0; SLOT_LEN]; 2],
            calls: 0,
            fail: None,
            qualified: true,
            writes: 0,
            increments: 0,
        })))
    }

    fn command<T>(&mut self, f: impl FnOnce(&mut State) -> T) -> Result<T, Error> {
        let mut s = self.0.borrow_mut();
        s.calls += 1;
        let fault = s.fail.filter(|(call, _)| *call == s.calls);
        if fault == Some((s.calls, false)) {
            return Err(Error::Storage);
        }
        let output = f(&mut s);
        if fault.is_some() {
            Err(Error::Storage)
        } else {
            Ok(output)
        }
    }
}
impl NvAccess for Io {
    fn qualify(&mut self) -> Result<(), Error> {
        if self.0.borrow().qualified {
            Ok(())
        } else {
            Err(Error::Storage)
        }
    }

    fn counter(&mut self) -> Result<u64, Error> {
        self.command(|s| s.counter)
    }

    fn read_slot(&mut self, index: usize) -> Result<Slot, Error> {
        self.command(|s| s.slots[index])
    }

    fn write_slot(&mut self, index: usize, value: &Slot) -> Result<(), Error> {
        self.command(|s| {
            s.writes += 1;
            s.slots[index] = *value;
        })
    }

    fn increment(&mut self) -> Result<(), Error> {
        self.command(|s| {
            s.increments += 1;
            s.counter += 1;
        })
    }
}
fn enrolled() -> Io {
    let io = Io::new();
    let mut store = NvStore::enrolling(io.clone(), 41).unwrap();
    assert_eq!(store.read_resolved(), Ok(None));
    assert_eq!(store.compare_exchange(None, &[1; 512]), CommitOutcome::Confirmed);
    io.0.borrow_mut().calls = 0;
    io
}
#[test]
fn initialization_is_explicit_and_never_uses_missing_state_as_enrollment() {
    let io = Io::new();
    assert!(NvStore::installed(io.clone()).unwrap().read_resolved().is_err());
    assert!(NvStore::enrolling(io.clone(), 40).unwrap().read_resolved().is_err());
    io.0.borrow_mut().qualified = false;
    assert!(NvStore::installed(io).is_err());
}
#[test]
fn counter_selects_exactly_one_complete_slot() {
    let io = enrolled();
    let mut store = NvStore::installed(io.clone()).unwrap();
    assert_eq!(store.read_resolved(), Ok(Some([1; 512])));
    let original = io.0.borrow().slots;
    assert_eq!(store.compare_exchange(Some(&[1; 512]), &[2; 512]), CommitOutcome::Confirmed);
    assert_eq!(store.read_resolved(), Ok(Some([2; 512])));
    assert_eq!(io.0.borrow().slots[0], original[0]);
    assert_eq!(io.0.borrow().counter, 43);
    // Restoring both old slots cannot restore the old counter.
    io.0.borrow_mut().slots = original;
    assert!(NvStore::installed(io).unwrap().read_resolved().is_err());
}
#[test]
fn every_command_interruption_preserves_old_or_new_selection_or_rejects() {
    let baseline = enrolled().0.borrow().clone();
    let probe = Io(Rc::new(RefCell::new(baseline.clone())));
    let mut store = NvStore::installed(probe.clone()).unwrap();
    assert_eq!(store.compare_exchange(Some(&[1; 512]), &[2; 512]), CommitOutcome::Confirmed);
    let commands = probe.0.borrow().calls;
    for call in 1..=commands {
        for after in [false, true] {
            let io = Io(Rc::new(RefCell::new(baseline.clone())));
            io.0.borrow_mut().fail = Some((call, after));
            let mut store = NvStore::installed(io.clone()).unwrap();
            assert_eq!(
                store.compare_exchange(Some(&[1; 512]), &[2; 512]),
                CommitOutcome::Uncertain,
                "{call}/{after}"
            );
            let writes = io.0.borrow().writes;
            let increments = io.0.borrow().increments;
            assert!(store.read_resolved().is_err());
            assert_eq!(
                store.compare_exchange(Some(&[1; 512]), &[2; 512]),
                CommitOutcome::Uncertain
            );
            assert_eq!(io.0.borrow().writes, writes);
            assert_eq!(io.0.borrow().increments, increments);
            io.0.borrow_mut().fail = None;
            let mut recovered = NvStore::installed(io.clone()).unwrap();
            let expected = if io.0.borrow().counter == 42 {
                [1; 512]
            } else {
                [2; 512]
            };
            assert_eq!(recovered.read_resolved(), Ok(Some(expected)), "{call}/{after}");
        }
    }
}
#[test]
fn torn_inactive_slot_keeps_current_but_torn_active_slot_cannot_fallback() {
    let io = enrolled();
    io.0.borrow_mut().slots[1][12] = 99;
    assert_eq!(NvStore::installed(io.clone()).unwrap().read_resolved(), Ok(Some([1; 512])));
    let mut store = NvStore::installed(io.clone()).unwrap();
    assert_eq!(store.compare_exchange(Some(&[1; 512]), &[2; 512]), CommitOutcome::Confirmed);
    io.0.borrow_mut().slots[1][12] ^= 1;
    assert!(NvStore::installed(io).unwrap().read_resolved().is_err());
}
#[test]
fn stale_expected_state_and_counter_exhaustion_submit_no_writes() {
    let io = enrolled();
    let before = io.0.borrow().writes;
    let mut store = NvStore::installed(io.clone()).unwrap();
    assert_eq!(store.compare_exchange(Some(&[9; 512]), &[2; 512]), CommitOutcome::Conflict);
    assert_eq!(io.0.borrow().writes, before);
    // An explicitly provisioned maximal counter cannot commit enrollment.
    let empty = Io::new();
    empty.0.borrow_mut().counter = u64::MAX;
    let mut store = NvStore::enrolling(empty.clone(), u64::MAX).unwrap();
    assert_eq!(store.compare_exchange(None, &[1; 512]), CommitOutcome::Rejected);
    assert_eq!(empty.0.borrow().writes, 0);
    assert_eq!(empty.0.borrow().increments, 0);
}
#[test]
fn duplicate_active_slot_and_dirty_enrollment_reject() {
    let io = enrolled();
    let slot = io.0.borrow().slots[0];
    io.0.borrow_mut().slots[1] = slot;
    assert!(NvStore::installed(io).unwrap().read_resolved().is_err());
    let io = Io::new();
    io.0.borrow_mut().slots[1][20] = 1;
    assert!(NvStore::enrolling(io, 41).unwrap().read_resolved().is_err());
}
