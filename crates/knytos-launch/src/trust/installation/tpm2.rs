//! Bounded TPM 2 NV reader for firmware command transports. Commands use the
//! standard password authorization session. There are no mutation or retry paths.
//! The separate [`fence`] adapter acquires a startup-scoped write fence once.

use zeroize::Zeroizing;

use super::{
    Error,
    nv::{
        NvAccess,
        SLOT_LEN,
        Slot,
    },
};
use crate::sha256;

pub mod crb;
pub mod fence;
pub mod fifo;
pub mod mmio;
pub mod recipient;

pub const RESPONSE_CAPACITY: usize = 1024;
const NO_SESSIONS: u16 = 0x8001;
const SESSIONS: u16 = 0x8002;
const NV_READ_PUBLIC: u32 = 0x169;
const NV_READ: u32 = 0x14e;
const PASSWORD_SESSION: u32 = 0x40000009;
const SHA256: u16 = 0x0b;

/// The platform must bind this owner to its trusted TPM and retain exclusive
/// access through boot selection. Successful submission returns the exact TPM
/// response length, including its ten-byte header. Every command is submitted
/// once. Transport failure supplies no output or retry authority.
pub trait SubmitCommand {
    fn submit(&mut self, command: &[u8], response: &mut [u8]) -> Result<usize, Error>;
}

pub struct ReadOnlyNv<'a, S: SubmitCommand> {
    transport: S,
    indices: [u32; 3],
    authorization: &'a [u8; 32],
}
impl<'a, S: SubmitCommand> ReadOnlyNv<'a, S> {
    pub fn new(
        transport: S,
        indices: [u32; 3],
        authorization: &'a [u8; 32],
    ) -> Result<Self, Error> {
        if indices.iter().any(|i| !(0x01000000..=0x01ffffff).contains(i))
            || indices[0] == indices[1]
            || indices[0] == indices[2]
            || indices[1] == indices[2]
        {
            return Err(Error::InvalidNvIndex);
        }
        Ok(Self {
            transport,
            indices,
            authorization,
        })
    }

    fn public(&mut self, index: u32, size: u16, attributes: u32) -> Result<(), Error> {
        let mut command = [0; 14];
        header(&mut command, NO_SESSIONS, NV_READ_PUBLIC);
        command[10..].copy_from_slice(&index.to_be_bytes());
        let mut response = Zeroizing::new([0; RESPONSE_CAPACITY]);
        let length = self.transport.submit(&command, &mut *response)?;
        let body = validate(&response[..], length, NO_SESSIONS)?;
        let mut fields = Fields(body);
        let public = fields.blob()?;
        let name = fields.blob()?;
        if !fields.0.is_empty() {
            return Err(Error::TpmMalformedResponse);
        }
        let mut fields = Fields(public);
        if fields.u32()? != index
            || fields.u16()? != SHA256
            || fields.u32()? != attributes
            || !fields.blob()?.is_empty()
            || fields.u16()? != size
            || !fields.0.is_empty()
        {
            return Err(Error::InvalidNvIndex);
        }
        if name.len() != 34
            || name[..2] != SHA256.to_be_bytes()
            || name[2..] != sha256::digest(public)
        {
            return Err(Error::TpmMalformedResponse);
        }
        Ok(())
    }

    fn read(&mut self, index: u32, output: &mut [u8]) -> Result<(), Error> {
        let length = u16::try_from(output.len()).map_err(|_| Error::TpmMalformedResponse)?;
        // Both arenas erase even after rejected submission or malformed replies.
        let mut command = Zeroizing::new([0; 67]);
        header(&mut *command, SESSIONS, NV_READ);
        command[10..14].copy_from_slice(&index.to_be_bytes());
        command[14..18].copy_from_slice(&index.to_be_bytes());
        command[18..22].copy_from_slice(&41u32.to_be_bytes());
        command[22..26].copy_from_slice(&PASSWORD_SESSION.to_be_bytes());
        // Empty nonce, no attributes, 32-byte authorization, then size/offset.
        command[29..31].copy_from_slice(&32u16.to_be_bytes());
        command[31..63].copy_from_slice(self.authorization);
        command[63..65].copy_from_slice(&length.to_be_bytes());
        let mut response = Zeroizing::new([0; RESPONSE_CAPACITY]);
        let size = self.transport.submit(&*command, &mut *response)?;
        let body = validate(&response[..], size, SESSIONS)?;
        let mut fields = Fields(body);
        let parameter_len =
            usize::try_from(fields.u32()?).map_err(|_| Error::TpmMalformedResponse)?;
        let parameters = fields.take(parameter_len)?;
        // TPM_RS_PW replies contain an empty nonce/HMAC and continueSession=1.
        if fields.0 != [0, 0, 1, 0, 0] {
            return Err(Error::TpmMalformedResponse);
        }
        let mut fields = Fields(parameters);
        let data = fields.blob()?;
        if data.len() != output.len() || !fields.0.is_empty() {
            return Err(Error::TpmMalformedResponse);
        }
        output.copy_from_slice(data);
        Ok(())
    }
}
impl<S: SubmitCommand> NvAccess for ReadOnlyNv<'_, S> {
    fn qualify(&mut self) -> Result<(), Error> {
        self.public(self.indices[0], 8, 0x22040014)?;
        self.public(self.indices[1], SLOT_LEN as u16, 0x22041004)?;
        self.public(self.indices[2], SLOT_LEN as u16, 0x22041004)
    }

    fn counter(&mut self) -> Result<u64, Error> {
        let mut value = [0; 8];
        self.read(self.indices[0], &mut value)?;
        Ok(u64::from_be_bytes(value))
    }

    fn read_slot(&mut self, slot: usize) -> Result<Slot, Error> {
        let index = *self
            .indices
            .get(slot.checked_add(1).ok_or(Error::InvalidNvIndex)?)
            .ok_or(Error::InvalidNvIndex)?;
        let mut value = [0; SLOT_LEN];
        self.read(index, &mut value)?;
        Ok(value)
    }

    fn write_slot(&mut self, _slot: usize, _value: &Slot) -> Result<(), Error> {
        Err(Error::Storage)
    }

    fn increment(&mut self) -> Result<(), Error> {
        Err(Error::Storage)
    }
}
fn header(bytes: &mut [u8], tag: u16, code: u32) {
    let length = bytes.len() as u32;
    bytes[..2].copy_from_slice(&tag.to_be_bytes());
    bytes[2..6].copy_from_slice(&length.to_be_bytes());
    bytes[6..10].copy_from_slice(&code.to_be_bytes());
}
fn validate(response: &[u8], length: usize, tag: u16) -> Result<&[u8], Error> {
    let response =
        response.get(..length).filter(|r| r.len() >= 10).ok_or(Error::TpmMalformedResponse)?;
    let mut fields = Fields(response);
    let actual_tag = fields.u16()?;
    if usize::try_from(fields.u32()?).ok() != Some(length) {
        return Err(Error::TpmMalformedResponse);
    }
    let code = fields.u32()?;
    if code != 0 {
        return if actual_tag == NO_SESSIONS && fields.0.is_empty() {
            Err(Error::TpmResponse(code))
        } else {
            Err(Error::TpmMalformedResponse)
        };
    }
    if actual_tag != tag {
        return Err(Error::TpmMalformedResponse);
    }
    Ok(fields.0)
}
struct Fields<'a>(&'a [u8]);
impl<'a> Fields<'a> {
    fn take(&mut self, len: usize) -> Result<&'a [u8], Error> {
        let data = self.0.get(..len).ok_or(Error::TpmMalformedResponse)?;
        self.0 = &self.0[len..];
        Ok(data)
    }

    fn u16(&mut self) -> Result<u16, Error> {
        Ok(u16::from_be_bytes(self.take(2)?.try_into().unwrap()))
    }

    fn u32(&mut self) -> Result<u32, Error> {
        Ok(u32::from_be_bytes(self.take(4)?.try_into().unwrap()))
    }

    fn blob(&mut self) -> Result<&'a [u8], Error> {
        let size = self.u16()? as usize;
        self.take(size)
    }
}
