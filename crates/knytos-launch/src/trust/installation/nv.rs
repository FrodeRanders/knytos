//! Two protected NV slots with a separate durable monotonic commit counter.
//! A slot write alone never selects boot authority. The transport owns the
//! global writer fence and must validate the TPM NV public definitions.

use super::{
    CommitOutcome,
    ENCODED_LEN,
    Error,
    ProtectedStore,
    Record,
};
use crate::sha256;

pub const SLOT_LEN: usize = 8 + ENCODED_LEN + 32;
pub type Slot = [u8; SLOT_LEN];

/// Implement with an established TPM stack. The owner must exclude independent
/// writers throughout its lifetime, keep authorization private, and settle/fence
/// prior uncertain commands before returning from qualify. No outstanding command
/// may execute after a replacement transport starts using the same store.
///
/// Qualify exactly two ordinary persistent SLOT_LEN indices and one persistent
/// monotonic counter, with protected read/write/deletion policy. Reject ORDERLY
/// or data-clear-on-start attributes and weaker replacement definitions. A
/// separately qualified WRITE_STCLEAR lock clears only exclusion, not stored
/// data; its owner must acquire/verify that complete fence before use. Increment
/// must be one command, never replayed on uncertain completion. The TPM/transport
/// must reject corrupt counter state instead of returning an earlier value.
pub trait NvAccess {
    fn qualify(&mut self) -> Result<(), Error>;
    fn counter(&mut self) -> Result<u64, Error>;
    fn read_slot(&mut self, slot: usize) -> Result<Slot, Error>;
    fn write_slot(&mut self, slot: usize, value: &Slot) -> Result<(), Error>;
    fn increment(&mut self) -> Result<(), Error>;
}

pub struct NvStore<I: NvAccess> {
    io: I,
    enrollment_counter: Option<u64>,
    blocked: bool,
}

pub(super) struct Snapshot {
    pub(super) counter: u64,
    pub(super) active: Option<usize>,
    pub(super) record: Option<Record>,
}

impl<I: NvAccess> NvStore<I> {
    pub fn installed(mut io: I) -> Result<Self, Error> {
        io.qualify()?;
        Ok(Self {
            io,
            enrollment_counter: None,
            blocked: false,
        })
    }

    /// Separate authorized provisioning context, with the exact initialized
    /// counter captured by provisioning. Missing indices never authorize creation.
    pub fn enrolling(mut io: I, initialized_counter: u64) -> Result<Self, Error> {
        io.qualify()?;
        Ok(Self {
            io,
            enrollment_counter: Some(initialized_counter),
            blocked: false,
        })
    }

    pub(super) fn snapshot(&mut self) -> Result<Snapshot, Error> {
        if self.blocked {
            return Err(Error::Blocked);
        }
        let counter = self.io.counter()?;
        let slots = [self.io.read_slot(0)?, self.io.read_slot(1)?];
        if self.io.counter()? != counter {
            return Err(Error::Conflict);
        }
        let mut active = None;
        let mut record = None;
        for (index, slot) in slots.iter().enumerate() {
            if let Some((generation, candidate)) = decode(slot)
                && generation == counter
            {
                // Even equal duplicate active slots indicate an unsupported
                // store state. There is one selected slot per counter value.
                if active.is_some() {
                    return Err(Error::Storage);
                }
                active = Some(index);
                record = Some(candidate);
            }
        }
        if active.is_none()
            && (self.enrollment_counter != Some(counter)
                || slots.iter().any(|slot| *slot != [0; SLOT_LEN]))
        {
            return Err(Error::Storage);
        }
        Ok(Snapshot {
            counter,
            active,
            record,
        })
    }
}

impl<I: NvAccess> ProtectedStore for NvStore<I> {
    fn read_resolved(&mut self) -> Result<Option<Record>, Error> {
        match self.snapshot() {
            Ok(snapshot) => Ok(snapshot.record),
            Err(error) => {
                self.blocked = true;
                Err(error)
            }
        }
    }

    fn compare_exchange(
        &mut self,
        expected: Option<&Record>,
        replacement: &Record,
    ) -> CommitOutcome {
        let old = match self.snapshot() {
            Ok(snapshot) => snapshot,
            Err(_) => {
                self.blocked = true;
                return CommitOutcome::Uncertain;
            }
        };
        if old.record.as_ref() != expected {
            return CommitOutcome::Conflict;
        }
        let Some(next_counter) = old.counter.checked_add(1) else {
            return CommitOutcome::Rejected;
        };
        let target = old.active.map_or(0, |index| 1 - index);
        let candidate = encode(next_counter, replacement);
        // Never touch the active slot. Every transport error is treated as
        // uncertain, including a failed response after a completed command.
        let result = (|| {
            self.io.write_slot(target, &candidate)?;
            if self.io.read_slot(target)? != candidate || self.io.counter()? != old.counter {
                return Err(Error::Storage);
            }
            self.io.increment()?;
            let installed = self.snapshot()?;
            if installed.counter != next_counter
                || installed.active != Some(target)
                || installed.record.as_ref() != Some(replacement)
            {
                return Err(Error::Storage);
            }
            Ok(())
        })();
        match result {
            Ok(()) => {
                self.enrollment_counter = None;
                CommitOutcome::Confirmed
            }
            Err(_) => {
                self.blocked = true;
                CommitOutcome::Uncertain
            }
        }
    }
}

fn encode(counter: u64, record: &Record) -> Slot {
    let mut slot = [0; SLOT_LEN];
    slot[..8].copy_from_slice(&counter.to_be_bytes());
    slot[8..8 + ENCODED_LEN].copy_from_slice(record);
    let checksum = sha256::digest(&slot[..8 + ENCODED_LEN]);
    slot[8 + ENCODED_LEN..].copy_from_slice(&checksum);
    slot
}
fn decode(slot: &Slot) -> Option<(u64, Record)> {
    if slot[8 + ENCODED_LEN..] != sha256::digest(&slot[..8 + ENCODED_LEN]) {
        return None;
    }
    Some((
        u64::from_be_bytes(slot[..8].try_into().ok()?),
        slot[8..8 + ENCODED_LEN].try_into().ok()?,
    ))
}
