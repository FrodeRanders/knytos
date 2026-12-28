//! Bounded CRB command engine over one caller-owned MMIO page. No arbitrary
//! command/response DMA addresses, cancellation, reset, locality release or retry.
use core::mem::ManuallyDrop;

use zeroize::Zeroizing;

use super::{
    Error,
    RESPONSE_CAPACITY,
    SubmitCommand,
};

pub const PAGE_BYTES: usize = 4096;
const DATA_MIN: usize = 0x80;
const POLL_LIMIT: usize = 20_000_000;
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum CrbError {
    Profile,
    Busy,
    Deadline,
    Clock,
    Response,
    Blocked,
}
/// Own the mapped device page and monotonic clock source. Offsets are relative
/// to that page; all I/O is bounded. Keep mapping/locality live on abandonment.
pub trait Registers {
    fn read8(&mut self, offset: usize) -> u8;
    fn write8(&mut self, offset: usize, value: u8);
    fn read32(&mut self, offset: usize) -> u32;
    fn write32(&mut self, offset: usize, value: u32);
    fn ticks(&mut self) -> u64;
    fn barrier(&mut self);
}
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
struct Buffers {
    command: usize,
    command_len: usize,
    response: usize,
    response_len: usize,
}
pub struct Crb<I: Registers> {
    io: ManuallyDrop<I>,
    base: u64,
    frequency: u64,
    last_tick: u64,
    blocked: bool,
    buffers: Buffers,
}
pub struct CrbFailure<I: Registers> {
    _owner: ManuallyDrop<Crb<I>>,
    error: CrbError,
}
impl<I: Registers> CrbFailure<I> {
    pub fn error(&self) -> CrbError {
        self.error
    }
}

/// Parse one client TPM2 ACPI table. The caller must capture exactly one table
/// and ensure readable firmware backing before passing its bounded bytes here.
pub fn acpi_crb_base(bytes: &[u8], physical_mask: u64) -> Result<u64, CrbError> {
    if bytes.len() != 76
        || bytes[..4] != *b"TPM2"
        || u32::from_le_bytes(bytes[4..8].try_into().unwrap()) as usize != bytes.len()
        || bytes[8] != 4
        || bytes.iter().fold(0u8, |sum, b| sum.wrapping_add(*b)) != 0
        || bytes[36..40] != [0; 4]
        || u32::from_le_bytes(bytes[48..52].try_into().unwrap()) != 7
    {
        return Err(CrbError::Profile);
    }
    let control = u64::from_le_bytes(bytes[40..48].try_into().unwrap());
    let base = control.checked_sub(0x40).ok_or(CrbError::Profile)?;
    if base == 0
        || base & 0xfff != 0
        || base.checked_add(PAGE_BYTES as u64 - 1).is_none_or(|last| last & !physical_mask != 0)
        || bytes.get(52..64).is_some_and(|b| b != [0; 12])
    {
        return Err(CrbError::Profile);
    }
    Ok(base)
}
impl<I: Registers> Crb<I> {
    pub fn claim(io: I, base: u64, frequency: u64) -> Result<Self, CrbFailure<I>> {
        let mut engine = Self {
            io: ManuallyDrop::new(io),
            base,
            frequency,
            last_tick: 0,
            blocked: false,
            buffers: Buffers {
                command: 0,
                command_len: 0,
                response: 0,
                response_len: 0,
            },
        };
        let result = (|| {
            if base == 0
                || base & 0xfff != 0
                || base.checked_add(PAGE_BYTES as u64).is_none()
                || frequency == 0
                || frequency.checked_mul(2).is_none()
            {
                return Err(CrbError::Profile);
            }
            let deadline = engine.deadline()?;
            let interface = engine.io.read32(0x30);
            if interface & 0xff != 0x11
                || interface & (1 << 14) == 0
                || interface & (3 << 17) != (1 << 17)
                || engine.io.read32(0) & 0x9c != 0x80
            {
                return Err(CrbError::Profile);
            }
            engine.buffers = engine.buffers()?;
            if engine.io.read32(0x4c) != 0 || engine.io.read32(0x40) != 0 {
                return Err(CrbError::Busy);
            }
            engine.io.write32(0x08, 1);
            engine.wait(deadline, |io| io.read32(0) & 0x9e == 0x82 && io.read32(0x0c) & 3 == 1)?;
            Ok(())
        })();
        match result {
            Ok(()) => Ok(engine),
            Err(error) => {
                engine.blocked = true;
                Err(CrbFailure {
                    _owner: ManuallyDrop::new(engine),
                    error,
                })
            }
        }
    }

    fn buffers(&mut self) -> Result<Buffers, CrbError> {
        let command_len = self.io.read32(0x58) as usize;
        let command_address =
            u64::from(self.io.read32(0x5c)) | (u64::from(self.io.read32(0x60)) << 32);
        let response_len = self.io.read32(0x64) as usize;
        let response_address =
            u64::from(self.io.read32(0x68)) | (u64::from(self.io.read32(0x6c)) << 32);
        let offset = |address: u64, length: usize| -> Result<usize, CrbError> {
            let offset = usize::try_from(address.checked_sub(self.base).ok_or(CrbError::Profile)?)
                .map_err(|_| CrbError::Profile)?;
            if offset < DATA_MIN
                || length < RESPONSE_CAPACITY
                || offset.checked_add(length).is_none_or(|end| end > PAGE_BYTES)
            {
                return Err(CrbError::Profile);
            }
            Ok(offset)
        };
        Ok(Buffers {
            command: offset(command_address, command_len)?,
            command_len,
            response: offset(response_address, response_len)?,
            response_len,
        })
    }

    fn deadline(&mut self) -> Result<u64, CrbError> {
        let now = self.io.ticks();
        if now < self.last_tick {
            return Err(CrbError::Clock);
        }
        self.last_tick = now;
        now.checked_add(self.frequency.checked_mul(2).ok_or(CrbError::Clock)?)
            .ok_or(CrbError::Clock)
    }

    fn wait(
        &mut self,
        deadline: u64,
        mut ready: impl FnMut(&mut I) -> bool,
    ) -> Result<(), CrbError> {
        for _ in 0..POLL_LIMIT {
            let now = self.io.ticks();
            if now < self.last_tick {
                return Err(CrbError::Clock);
            }
            self.last_tick = now;
            if now > deadline {
                return Err(CrbError::Deadline);
            }
            if ready(&mut self.io) {
                return Ok(());
            }
            core::hint::spin_loop();
        }
        Err(CrbError::Deadline)
    }

    fn exchange(&mut self, command: &[u8], output: &mut [u8]) -> Result<usize, CrbError> {
        if self.blocked {
            return Err(CrbError::Blocked);
        }
        let result = (|| {
            let deadline = self.deadline()?;
            if command.len() < 10
                || command.len() > self.buffers.command_len
                || u32::from_be_bytes(command[2..6].try_into().unwrap()) as usize != command.len()
                || output.len() < 10
            {
                return Err(CrbError::Profile);
            }
            if self.buffers()? != self.buffers
                || self.io.read32(0) & 0x9e != 0x82
                || self.io.read32(0x0c) & 3 != 1
                || self.io.read32(0x4c) != 0
                || self.io.read32(0x40) != 0
            {
                return Err(CrbError::Busy);
            }
            self.io.write32(0x40, 1);
            self.wait(deadline, |io| io.read32(0x40) & 1 == 0 && io.read32(0x44) & 3 == 0)?;
            for (offset, byte) in command.iter().enumerate() {
                self.io.write8(self.buffers.command + offset, *byte);
            }
            self.io.barrier();
            self.io.write32(0x4c, 1);
            self.wait(deadline, |io| io.read32(0x4c) & 1 == 0)?;
            self.io.barrier();
            if self.io.read32(0x44) & 3 != 0
                || self.io.read32(0) & 0x9e != 0x82
                || self.io.read32(0x0c) & 3 != 1
                || self.buffers()? != self.buffers
            {
                return Err(CrbError::Response);
            }
            let mut response = Zeroizing::new([0; RESPONSE_CAPACITY]);
            for offset in 0..10 {
                response[offset] = self.io.read8(self.buffers.response + offset);
            }
            let length = u32::from_be_bytes(response[2..6].try_into().unwrap()) as usize;
            if !matches!(u16::from_be_bytes(response[..2].try_into().unwrap()), 0x8001 | 0x8002)
                || length < 10
                || length > output.len()
                || length > response.len()
                || length > self.buffers.response_len
            {
                return Err(CrbError::Response);
            }
            for offset in 10..length {
                response[offset] = self.io.read8(self.buffers.response + offset);
            }
            // Confirmed completion permits erasing only these captured, owned
            // page-local buffers. Timeout never wipes an in-flight command.
            for offset in 0..command.len() {
                self.io.write8(self.buffers.command + offset, 0);
            }
            for offset in 0..length {
                self.io.write8(self.buffers.response + offset, 0);
            }
            self.io.barrier();
            output[..length].copy_from_slice(&response[..length]);
            Ok(length)
        })();
        if result.is_err() {
            self.blocked = true;
        }
        result
    }
}
impl<I: Registers> SubmitCommand for Crb<I> {
    fn submit(&mut self, command: &[u8], output: &mut [u8]) -> Result<usize, Error> {
        self.exchange(command, output).map_err(|e| {
            if e == CrbError::Response {
                Error::TpmMalformedResponse
            } else {
                Error::Storage
            }
        })
    }
}
