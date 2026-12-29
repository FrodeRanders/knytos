//! Pure validation of the implemented Arm system-register virtual timer.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Table,
    Unsupported,
    Interrupt,
    Frequency,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Description {
    pub intid: u32,
    pub active_low: bool,
    pub always_on: bool,
}

pub fn counter_period_ps(frequency: u64) -> Result<u128, Error> {
    // CNTFRQ_EL0 has a 32-bit frequency field. Reserved high bits, zero and
    // any rate that would make duration arithmetic degenerate are invalid.
    if !(1..=u32::MAX as u64).contains(&frequency) {
        return Err(Error::Frequency);
    }
    Ok(1_000_000_000_000u128 / u128::from(frequency))
}

fn u32_at(bytes: &[u8], offset: usize) -> u32 {
    u32::from_le_bytes(bytes[offset..offset + 4].try_into().unwrap())
}

impl Description {
    /// GTDT revisions 2/3, using only the EL1 virtual system-register timer.
    /// Memory-mapped timer records are not activated; their outer record
    /// boundaries must still consume the declared array exactly.
    pub fn from_gtdt(bytes: &[u8]) -> Result<Self, Error> {
        if !(96..=65536).contains(&bytes.len())
            || &bytes[..4] != b"GTDT"
            || u32_at(bytes, 4) as usize != bytes.len()
            || bytes.iter().fold(0u8, |sum, byte| sum.wrapping_add(*byte)) != 0
        {
            return Err(Error::Table);
        }
        let header = match bytes[8] {
            2 => 96,
            3 => 104,
            _ => return Err(Error::Unsupported),
        };
        if bytes.len() < header {
            return Err(Error::Table);
        }
        let intid = u32_at(bytes, 64);
        let flags = u32_at(bytes, 68);
        // The driver implements level PPIs only. Polarity is fixed by the
        // platform wiring (GIC ICFGR does not program it), so preserve it.
        if !(16..32).contains(&intid) || flags & !6 != 0 {
            return Err(Error::Interrupt);
        }
        let count = u32_at(bytes, 88) as usize;
        let mut offset = u32_at(bytes, 92) as usize;
        if count == 0 {
            if offset != 0 || bytes.len() != header {
                return Err(Error::Table);
            }
        } else {
            if count > 256
                || offset < header
                || offset > bytes.len()
                || bytes[header..offset].iter().any(|byte| *byte != 0)
            {
                return Err(Error::Table);
            }
            for _ in 0..count {
                let entry = bytes.get(offset..offset + 4).ok_or(Error::Table)?;
                let length = usize::from(u16::from_le_bytes([entry[1], entry[2]]));
                let minimum = match entry[0] {
                    0 => 20,
                    1 => 28,
                    _ => 4,
                };
                if length < minimum || bytes.get(offset..offset + length).is_none() {
                    return Err(Error::Table);
                }
                offset += length;
            }
            if offset != bytes.len() {
                return Err(Error::Table);
            }
        }
        Ok(Self {
            intid,
            active_low: flags & 2 != 0,
            always_on: flags & 4 != 0,
        })
    }

    pub fn accepts_dispatch(self, requested: u32) -> bool {
        requested == self.intid
    }
}

#[cfg(test)]
#[path = "arm_timer_tests.rs"]
mod tests;
