//! Pure validation for the current single-I/O-APIC, 256-GSI routing profile.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Table,
    Entry,
    Missing,
    Duplicate,
    Address,
    Unsupported,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Descriptor {
    pub id: u8,
    pub address: u64,
    pub gsi_base: u32,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct PinRange {
    gsi_base: u32,
    count: u32,
}

impl PinRange {
    pub fn pin(self, gsi: u32) -> Option<u32> {
        gsi.checked_sub(self.gsi_base).filter(|pin| *pin < self.count)
    }

    pub fn count(self) -> u32 {
        self.count
    }
}

impl Descriptor {
    /// Qualify the actual controller before publishing routing metadata. Indexed
    /// register selection is a hardware-adapter access, never a topology probe
    /// at an unadvertised address. No redirection entry is changed here.
    pub fn qualify(self, id: u32, version: u32) -> Result<PinRange, Error> {
        if id & !0x0f00_0000 != 0
            || (id >> 24) != u32::from(self.id)
            || !matches!(version & 0xff, 0x11 | 0x20)
            || version & !0x01ff_00ff != 0
        {
            return Err(Error::Unsupported);
        }
        let count = ((version >> 16) & 0xff) + 1;
        // IOREGSEL has an 8-bit register index. The last redirection register
        // is 0x10 + 2*(count-1) + 1; never wrap into another register bank.
        if count > 120 || self.gsi_base.checked_add(count).is_none_or(|end| end > 256) {
            return Err(Error::Unsupported);
        }
        Ok(PinRange {
            gsi_base: self.gsi_base,
            count,
        })
    }
}

pub fn parse(bytes: &[u8], physical_mask: u64) -> Result<Descriptor, Error> {
    if !(44..=65536).contains(&bytes.len())
        || &bytes[..4] != b"APIC"
        || u32::from_le_bytes(bytes[4..8].try_into().unwrap()) as usize != bytes.len()
        || bytes.iter().fold(0u8, |sum, byte| sum.wrapping_add(*byte)) != 0
    {
        return Err(Error::Table);
    }
    let mut offset = 44;
    let mut selected = None;
    while offset < bytes.len() {
        let header = bytes.get(offset..offset + 2).ok_or(Error::Entry)?;
        let length = usize::from(header[1]);
        let minimum = match header[0] {
            0 | 3 => 8,
            1 | 5 | 10 => 12,
            2 => 10,
            4 => 6,
            9 => 16,
            _ => 2,
        };
        if length < minimum {
            return Err(Error::Entry);
        }
        let entry = bytes.get(offset..offset + length).ok_or(Error::Entry)?;
        if entry[0] == 1 {
            if selected.is_some() {
                return Err(Error::Duplicate);
            }
            if length != 12 || entry[2] > 15 || entry[3] != 0 {
                return Err(Error::Unsupported);
            }
            let address = u64::from(u32::from_le_bytes(entry[4..8].try_into().unwrap()));
            let end = address.checked_add(4096).ok_or(Error::Address)?;
            if address == 0
                || !address.is_multiple_of(4096)
                || address & !physical_mask != 0
                || (end - 1) & !physical_mask != 0
            {
                return Err(Error::Address);
            }
            let gsi_base = u32::from_le_bytes(entry[8..12].try_into().unwrap());
            if gsi_base >= 256 {
                return Err(Error::Unsupported);
            }
            selected = Some(Descriptor {
                id: entry[2],
                address,
                gsi_base,
            });
        }
        offset += length;
    }
    selected.ok_or(Error::Missing)
}

#[cfg(test)]
#[path = "ioapic_tests.rs"]
mod tests;
