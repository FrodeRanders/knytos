//! Bounded FADT subset for Arm's mandatory PSCI firmware conduit.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum PsciConduit {
    Smc,
    Hvc,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Table,
    Unsupported,
}

pub fn psci_conduit(bytes: &[u8]) -> Result<PsciConduit, Error> {
    if !(268..=65536).contains(&bytes.len())
        || &bytes[..4] != b"FACP"
        || u32::from_le_bytes(bytes[4..8].try_into().unwrap()) as usize != bytes.len()
        || bytes.iter().fold(0u8, |sum, byte| sum.wrapping_add(*byte)) != 0
    {
        return Err(Error::Table);
    }
    // ARM_BOOT_ARCH and the minor version first appeared in FADT 5.1.
    match (bytes[8], bytes[131]) {
        (5, 1..) => {}
        (6, _) if bytes.len() >= 276 => {}
        _ => return Err(Error::Unsupported),
    }
    let flags = u16::from_le_bytes(bytes[129..131].try_into().unwrap());
    let fixed_flags = u32::from_le_bytes(bytes[112..116].try_into().unwrap());
    if flags & !3 != 0 || flags & 1 == 0 || fixed_flags & (1 << 20) == 0 {
        return Err(Error::Unsupported);
    }
    Ok(if flags & 2 != 0 {
        PsciConduit::Hvc
    } else {
        PsciConduit::Smc
    })
}

#[cfg(test)]
#[path = "fadt_tests.rs"]
mod tests;
