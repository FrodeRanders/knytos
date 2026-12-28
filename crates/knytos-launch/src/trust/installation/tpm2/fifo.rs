//! Locality-zero TPM 2 FIFO engine. One accepted command, one absolute budget,
//! exact response drain/acknowledgement; uncertainty retains the complete owner.
use core::mem::ManuallyDrop;

use zeroize::Zeroizing;

use super::{
    Error,
    RESPONSE_CAPACITY,
    SubmitCommand,
    mmio::Registers,
};

pub mod fdt;
const ACCESS: usize = 0;
const CAPS: usize = 0x14;
const STATUS: usize = 0x18;
const DATA: usize = 0x24;
const INTERFACE: usize = 0x30;
const ID: usize = 0xf00;
const VALID: u32 = 0x80;
const READY: u32 = 0x40;
const AVAILABLE: u32 = 0x10;
const EXPECT: u32 = 8;
const FAMILY: u32 = 1 << 26;
const POLL_LIMIT: usize = 20_000_000;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum FifoError {
    Profile,
    Busy,
    Deadline,
    Clock,
    Response,
    Blocked,
}
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Phase {
    Claiming,
    Idle,
    Preparing,
    Receiving {
        sent: usize,
    },
    Executing,
    Draining {
        received: usize,
    },
    Acknowledging,
}
pub struct Fifo<I: Registers> {
    io: ManuallyDrop<I>,
    frequency: u64,
    last_tick: u64,
    profile: [u32; 3],
    phase: Phase,
    blocked: bool,
}
pub struct FifoFailure<I: Registers> {
    owner: ManuallyDrop<Fifo<I>>,
    error: FifoError,
}
impl<I: Registers> FifoFailure<I> {
    pub fn error(&self) -> FifoError {
        self.error
    }

    pub fn phase(&self) -> Phase {
        self.owner.phase
    }
}
struct Budget {
    deadline: u64,
    remaining: usize,
}
impl<I: Registers> Fifo<I> {
    /// Claim one exclusively owned, already quiescent locality-zero interface.
    ///
    /// # Safety
    /// The platform must prove completed reset or a quiescent transport handover
    /// and exclude all other users. FIFO exposes no START bit distinguishing an
    /// idle interface from an executing command with no response yet. Register
    /// observation alone cannot authorize CommandReady (which can abort work).
    /// Retain the actual mapping, device identity and original backing in `io`.
    pub unsafe fn claim_quiescent(io: I, frequency: u64) -> Result<Self, FifoFailure<I>> {
        let mut engine = Self {
            io: ManuallyDrop::new(io),
            frequency,
            last_tick: 0,
            profile: [0; 3],
            phase: Phase::Claiming,
            blocked: false,
        };
        let result = (|| {
            if frequency == 0 || frequency.checked_mul(2).is_none() {
                return Err(FifoError::Profile);
            }
            let mut budget = engine.budget()?;
            engine.profile =
                [engine.io.read32(INTERFACE), engine.io.read32(CAPS), engine.io.read32(ID)];
            if engine.profile[0] & 0x600ff != 0
                || engine.profile[0] & (1 << 13) == 0
                || engine.profile[1] >> 28 != 3
                || matches!(engine.profile[2], 0 | u32::MAX)
            {
                return Err(FifoError::Profile);
            }
            engine.wait(&mut budget, |io| io.read8(ACCESS) & 0x80 != 0)?;
            let access = engine.io.read8(ACCESS);
            if access & 0x1e != 0 {
                return Err(FifoError::Busy);
            }
            if access & 0x20 == 0 {
                engine.io.write8(ACCESS, 2);
            }
            engine.wait(&mut budget, |io| io.read8(ACCESS) & 0xbe == 0xa0)?;
            let status = engine.status_raw(&mut budget)?;
            if status & VALID != 0
                && (status & AVAILABLE != 0 || (status & EXPECT != 0 && status & READY == 0))
            {
                return Err(FifoError::Busy);
            }
            engine.phase = Phase::Idle;
            Ok(())
        })();
        match result {
            Ok(()) => Ok(engine),
            Err(error) => {
                engine.blocked = true;
                Err(FifoFailure {
                    owner: ManuallyDrop::new(engine),
                    error,
                })
            }
        }
    }

    pub fn phase(&self) -> Phase {
        self.phase
    }

    fn budget(&mut self) -> Result<Budget, FifoError> {
        let now = self.io.ticks();
        if now < self.last_tick {
            return Err(FifoError::Clock);
        }
        self.last_tick = now;
        Ok(Budget {
            deadline: now
                .checked_add(self.frequency.checked_mul(2).ok_or(FifoError::Clock)?)
                .ok_or(FifoError::Clock)?,
            remaining: POLL_LIMIT,
        })
    }

    fn observe(&mut self, budget: &mut Budget) -> Result<(), FifoError> {
        if budget.remaining == 0 {
            return Err(FifoError::Deadline);
        }
        budget.remaining -= 1;
        let now = self.io.ticks();
        if now < self.last_tick {
            return Err(FifoError::Clock);
        }
        self.last_tick = now;
        if now > budget.deadline {
            return Err(FifoError::Deadline);
        }
        Ok(())
    }

    fn wait(
        &mut self,
        budget: &mut Budget,
        mut ready: impl FnMut(&mut I) -> bool,
    ) -> Result<(), FifoError> {
        loop {
            self.observe(budget)?;
            if ready(&mut self.io) {
                return Ok(());
            }
            core::hint::spin_loop();
        }
    }

    fn profile(&mut self) -> Result<(), FifoError> {
        if self.io.read32(INTERFACE) != self.profile[0]
            || self.io.read32(CAPS) != self.profile[1]
            || self.io.read32(ID) != self.profile[2]
        {
            return Err(FifoError::Profile);
        }
        Ok(())
    }

    fn status(&mut self, budget: &mut Budget) -> Result<u32, FifoError> {
        loop {
            let status = self.status_raw(budget)?;
            if status & VALID != 0 {
                return Ok(status);
            }
            core::hint::spin_loop();
        }
    }

    fn status_raw(&mut self, budget: &mut Budget) -> Result<u32, FifoError> {
        self.observe(budget)?;
        if self.io.read8(ACCESS) & 0xbe != 0xa0 {
            return Err(FifoError::Busy);
        }
        let status = self.io.read32(STATUS);
        if status & (3 << 26) != FAMILY || status & 0x23 != 0 {
            return Err(FifoError::Profile);
        }
        Ok(status)
    }

    fn burst(
        &mut self,
        budget: &mut Budget,
        received: bool,
        progress: usize,
    ) -> Result<usize, FifoError> {
        loop {
            let s = if !received && progress == 0 {
                self.status_raw(budget)?
            } else {
                self.status(budget)?
            };
            if received {
                if s & EXPECT != 0 || (progress != 0 && s & AVAILABLE == 0) {
                    return Err(FifoError::Response);
                }
                if s & AVAILABLE == 0 {
                    core::hint::spin_loop();
                    continue;
                }
            } else if (s & VALID != 0 && s & AVAILABLE != 0)
                || (progress != 0 && s & EXPECT == 0)
                || (progress == 0 && s & READY == 0)
            {
                return Err(FifoError::Response);
            }
            let burst = ((s >> 8) & 0xffff) as usize;
            if burst != 0 {
                return Ok(burst);
            }
            core::hint::spin_loop();
        }
    }

    fn receive(
        &mut self,
        budget: &mut Budget,
        bytes: &mut [u8],
        offset: usize,
    ) -> Result<(), FifoError> {
        let mut done = 0;
        while done < bytes.len() {
            let burst = self.burst(budget, true, offset + done)?.min(bytes.len() - done);
            for byte in &mut bytes[done..done + burst] {
                let s = self.status(budget)?;
                if s & AVAILABLE == 0 || s & EXPECT != 0 {
                    return Err(FifoError::Response);
                }
                self.phase = Phase::Draining {
                    received: match self.phase {
                        Phase::Draining {
                            received,
                        } => received + 1,
                        _ => 1,
                    },
                };
                *byte = self.io.read8(DATA);
            }
            done += burst;
        }
        Ok(())
    }

    fn exchange(&mut self, command: &[u8], output: &mut [u8]) -> Result<usize, FifoError> {
        if self.blocked {
            return Err(FifoError::Blocked);
        }
        let result = (|| {
            if command.len() < 10
                || command.len() > RESPONSE_CAPACITY
                || output.len() < 10
                || !matches!(u16::from_be_bytes(command[..2].try_into().unwrap()), 0x8001 | 0x8002)
                || u32::from_be_bytes(command[2..6].try_into().unwrap()) as usize != command.len()
            {
                return Err(FifoError::Profile);
            }
            let mut budget = self.budget()?;
            self.profile()?;
            let idle = self.status_raw(&mut budget)?;
            if idle & VALID != 0
                && (idle & AVAILABLE != 0 || (idle & EXPECT != 0 && idle & READY == 0))
            {
                return Err(FifoError::Busy);
            }
            self.phase = Phase::Preparing;
            self.io.write8(STATUS, READY as u8);
            loop {
                let s = self.status_raw(&mut budget)?;
                if s & VALID != 0 && s & AVAILABLE != 0 {
                    return Err(FifoError::Response);
                }
                if s & READY != 0 {
                    break;
                }
                core::hint::spin_loop();
            }
            let mut sent = 0;
            while sent < command.len() - 1 {
                let n = self.burst(&mut budget, false, sent)?.min(command.len() - 1 - sent);
                for byte in &command[sent..sent + n] {
                    sent += 1;
                    self.phase = Phase::Receiving {
                        sent,
                    };
                    self.io.write8(DATA, *byte);
                }
                self.io.barrier();
            }
            self.burst(&mut budget, false, sent)?;
            self.phase = Phase::Receiving {
                sent: command.len(),
            };
            self.io.write8(DATA, command[command.len() - 1]);
            self.io.barrier();
            loop {
                let s = self.status(&mut budget)?;
                if s & AVAILABLE != 0 {
                    return Err(FifoError::Response);
                }
                if s & EXPECT == 0 {
                    break;
                }
                core::hint::spin_loop();
            }
            self.phase = Phase::Executing;
            self.io.write8(STATUS, 0x20);
            self.io.barrier();
            let mut response = Zeroizing::new([0; RESPONSE_CAPACITY]);
            self.receive(&mut budget, &mut response[..10], 0)?;
            let length = u32::from_be_bytes(response[2..6].try_into().unwrap()) as usize;
            if !matches!(u16::from_be_bytes(response[..2].try_into().unwrap()), 0x8001 | 0x8002)
                || length < 10
                || length > response.len()
                || length > output.len()
            {
                return Err(FifoError::Response);
            }
            self.receive(&mut budget, &mut response[10..length], 10)?;
            if self.status(&mut budget)? & (AVAILABLE | EXPECT) != 0 {
                return Err(FifoError::Response);
            }
            self.profile()?;
            // Only exact, confirmed drain permits CommandReady acknowledgement.
            // On uncertainty this write would abort/discard work and is forbidden.
            self.phase = Phase::Acknowledging;
            self.io.write8(STATUS, READY as u8);
            loop {
                let s = self.status_raw(&mut budget)?;
                if s & VALID != 0 && s & AVAILABLE != 0 {
                    return Err(FifoError::Response);
                }
                if s & READY != 0 {
                    break;
                }
                core::hint::spin_loop();
            }
            self.io.barrier();
            self.profile()?;
            self.phase = Phase::Idle;
            output[..length].copy_from_slice(&response[..length]);
            Ok(length)
        })();
        if result.is_err() {
            self.blocked = true;
        }
        result
    }
}
impl<I: Registers> SubmitCommand for Fifo<I> {
    fn submit(&mut self, command: &[u8], output: &mut [u8]) -> Result<usize, Error> {
        self.exchange(command, output).map_err(|error| {
            if error == FifoError::Response {
                Error::TpmMalformedResponse
            } else {
                Error::Storage
            }
        })
    }
}
