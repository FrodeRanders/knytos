//! One-shot startup-scoped NV write exclusion. No unlock, retry or enrollment.
use core::mem::ManuallyDrop;

use zeroize::Zeroizing;

use super::{
    Fields,
    NO_SESSIONS,
    PASSWORD_SESSION,
    RESPONSE_CAPACITY,
    ReadOnlyNv,
    SESSIONS,
    SHA256,
    SubmitCommand,
    header,
    validate,
};
use crate::trust::installation::{
    Error,
    nv::{
        NvAccess,
        SLOT_LEN,
        Slot,
    },
};

const NV_WRITE_LOCK: u32 = 0x138;
const PCR_READ: u32 = 0x17e;
const LOCKED: u32 = 0x800;
const ATTRIBUTES: [u32; 3] = [0x22044014, 0x22045004, 0x22045004];

/// A pending fence retains its transport on abandonment. Acquisition consumes
/// this owner once; every failure returns an inert owner without a retry API.
pub struct PendingFence<'a, S: SubmitCommand> {
    reader: ManuallyDrop<ReadOnlyNv<'a, S>>,
    attempted: u8,
}
pub struct FenceFailure<'a, S: SubmitCommand> {
    owner: PendingFence<'a, S>,
    error: Error,
}
impl<S: SubmitCommand> FenceFailure<'_, S> {
    pub fn error(&self) -> Error {
        self.error
    }

    /// Includes the command whose response failed: it may have taken effect.
    pub fn attempted_locks(&self) -> u8 {
        self.owner.attempted
    }
}
/// This owner must stay live through selection and any future key use. It
/// prevents ordinary NV writes only until startup clears the locks. Hierarchy
/// deletion/reset exclusion and TPM identity remain the platform's obligations.
pub struct FencedNv<'a, S: SubmitCommand> {
    pub(super) reader: ManuallyDrop<ReadOnlyNv<'a, S>>,
    pub(super) blocked: bool,
    pub(super) release_started: bool,
}
/// A public observation, never an authenticated enrollment or release decision.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct PcrSnapshot {
    pub update_counter: u32,
    pub pcr4: [u8; 32],
    pub pcr7: [u8; 32],
}
impl<'a, S: SubmitCommand> PendingFence<'a, S> {
    /// Kernel handover boundary: verify an already-locked profile without
    /// replaying guard acquisition. Platform/transport origin and prior writer
    /// quiescence are caller obligations; this alone proves no measured chain.
    pub fn adopt_locked(mut self) -> Result<FencedNv<'a, S>, FenceFailure<'a, S>> {
        match qualify(&mut self.reader, LOCKED) {
            Ok(()) => Ok(FencedNv {
                reader: self.reader,
                blocked: false,
                release_started: false,
            }),
            Err(error) => Err(FenceFailure {
                owner: self,
                error,
            }),
        }
    }

    pub fn new(
        transport: S,
        indices: [u32; 3],
        authorization: &'a [u8; 32],
    ) -> Result<Self, Error> {
        Ok(Self {
            reader: ManuallyDrop::new(ReadOnlyNv::new(transport, indices, authorization)?),
            attempted: 0,
        })
    }

    pub fn acquire(mut self) -> Result<FencedNv<'a, S>, FenceFailure<'a, S>> {
        let result = (|| {
            // Validate every exact unlocked definition before the first mutation.
            qualify(&mut self.reader, 0)?;
            for index in self.reader.indices {
                self.attempted += 1;
                let mut command = Zeroizing::new([0; 63]);
                header(&mut *command, SESSIONS, NV_WRITE_LOCK);
                command[10..14].copy_from_slice(&index.to_be_bytes());
                command[14..18].copy_from_slice(&index.to_be_bytes());
                command[18..22].copy_from_slice(&41u32.to_be_bytes());
                command[22..26].copy_from_slice(&PASSWORD_SESSION.to_be_bytes());
                command[29..31].copy_from_slice(&32u16.to_be_bytes());
                command[31..].copy_from_slice(self.reader.authorization);
                let mut response = Zeroizing::new([0; RESPONSE_CAPACITY]);
                let length = self.reader.transport.submit(&*command, &mut *response)?;
                let body = validate(&response[..], length, SESSIONS)?;
                if body != [0, 0, 0, 0, 0, 0, 1, 0, 0] {
                    return Err(Error::TpmMalformedResponse);
                }
            }
            // A successful mutation reply is insufficient. Verify exact locked
            // attributes and recomputed public names for all participating NV.
            qualify(&mut self.reader, LOCKED)
        })();
        match result {
            Ok(()) => Ok(FencedNv {
                reader: self.reader,
                blocked: false,
                release_started: false,
            }),
            Err(error) => Err(FenceFailure {
                owner: self,
                error,
            }),
        }
    }
}
fn qualify<S: SubmitCommand>(reader: &mut ReadOnlyNv<'_, S>, locked: u32) -> Result<(), Error> {
    for (position, attrs) in ATTRIBUTES.iter().enumerate() {
        reader.public(
            reader.indices[position],
            if position == 0 {
                8
            } else {
                SLOT_LEN as u16
            },
            attrs | locked,
        )?;
    }
    Ok(())
}
impl<S: SubmitCommand> FencedNv<'_, S> {
    fn observe<T>(
        &mut self,
        operation: impl FnOnce(&mut ReadOnlyNv<'_, S>) -> Result<T, Error>,
    ) -> Result<T, Error> {
        if self.blocked {
            return Err(Error::Blocked);
        }
        let result = operation(&mut self.reader);
        if result.is_err() {
            self.blocked = true;
        }
        result
    }

    /// Read exactly SHA-256 PCRs 4 and 7. A changing counter belongs to this
    /// observation; callers cannot turn it into a protected expected policy.
    pub fn pcr_snapshot(&mut self) -> Result<PcrSnapshot, Error> {
        self.observe(capture_pcr)
    }
}
fn capture_pcr<S: SubmitCommand>(reader: &mut ReadOnlyNv<'_, S>) -> Result<PcrSnapshot, Error> {
    let mut command = [0; 20];
    header(&mut command, NO_SESSIONS, PCR_READ);
    command[10..14].copy_from_slice(&1u32.to_be_bytes());
    command[14..16].copy_from_slice(&SHA256.to_be_bytes());
    command[16..].copy_from_slice(&[3, 0x90, 0, 0]);
    let mut response = Zeroizing::new([0; RESPONSE_CAPACITY]);
    let length = reader.transport.submit(&command, &mut *response)?;
    let mut fields = Fields(validate(&response[..], length, NO_SESSIONS)?);
    let update_counter = fields.u32()?;
    if fields.u32()? != 1
        || fields.u16()? != SHA256
        || fields.take(4)? != [3, 0x90, 0, 0]
        || fields.u32()? != 2
    {
        return Err(Error::TpmMalformedResponse);
    }
    let pcr4 = fields.blob()?.try_into().map_err(|_| Error::TpmMalformedResponse)?;
    let pcr7 = fields.blob()?.try_into().map_err(|_| Error::TpmMalformedResponse)?;
    if !fields.0.is_empty() {
        return Err(Error::TpmMalformedResponse);
    }
    Ok(PcrSnapshot {
        update_counter,
        pcr4,
        pcr7,
    })
}
// Borrow the complete fence into NvStore; construction/selection errors cannot
// destroy its transport or permit reacquisition. No write operation is exposed.
impl<S: SubmitCommand> NvAccess for &mut FencedNv<'_, S> {
    fn qualify(&mut self) -> Result<(), Error> {
        self.observe(|reader| qualify(reader, LOCKED))
    }

    fn counter(&mut self) -> Result<u64, Error> {
        self.observe(|reader| reader.counter())
    }

    fn read_slot(&mut self, slot: usize) -> Result<Slot, Error> {
        self.observe(|reader| reader.read_slot(slot))
    }

    fn write_slot(&mut self, _: usize, _: &Slot) -> Result<(), Error> {
        Err(Error::Storage)
    }

    fn increment(&mut self) -> Result<(), Error> {
        Err(Error::Storage)
    }
}
