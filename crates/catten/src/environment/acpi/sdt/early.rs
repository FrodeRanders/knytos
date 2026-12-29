//! Common byte validation for the single captured firmware catalog.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Unavailable,
    Root,
    Table,
    Duplicate,
    Address,
    Unsupported,
    Backing,
    Capacity,
    Missing,
    Overlap,
}

pub const MAX_TABLE: usize = 65536;
pub const MAX_ROOT_TABLES: usize = 256;

pub fn checksum(bytes: &[u8]) -> bool {
    bytes.iter().fold(0u8, |sum, byte| sum.wrapping_add(*byte)) == 0
}

pub fn physical_span(address: u64, length: usize, mask: u64) -> Result<(), Error> {
    let end = address.checked_add(length as u64).ok_or(Error::Address)?;
    if address == 0 || length == 0 || address & !mask != 0 || (end - 1) & !mask != 0 {
        return Err(Error::Address);
    }
    Ok(())
}

pub fn table(bytes: &[u8]) -> Result<(), Error> {
    if !(36..=MAX_TABLE).contains(&bytes.len())
        || u32::from_le_bytes(bytes[4..8].try_into().unwrap()) as usize != bytes.len()
        || !checksum(bytes)
    {
        return Err(Error::Table);
    }
    Ok(())
}

/// Validate the complete supported ACPI 2+ 36-byte RSDP before following XSDT.
pub fn xsdt_address(rsdp: &[u8]) -> Result<u64, Error> {
    if rsdp.len() != 36
        || &rsdp[..8] != b"RSD PTR "
        || rsdp[15] < 2
        || u32::from_le_bytes(rsdp[20..24].try_into().unwrap()) != 36
        || !checksum(&rsdp[..20])
        || !checksum(rsdp)
    {
        return Err(Error::Root);
    }
    Ok(u64::from_le_bytes(rsdp[24..32].try_into().unwrap()))
}

pub fn xsdt_entries(xsdt: &[u8]) -> Result<&[[u8; 8]], Error> {
    table(xsdt)?;
    if &xsdt[..4] != b"XSDT"
        || !(xsdt.len() - 36).is_multiple_of(8)
        || (xsdt.len() - 36) / 8 > MAX_ROOT_TABLES
    {
        return Err(Error::Root);
    }
    Ok(xsdt[36..].as_chunks::<8>().0)
}

#[cfg(test)]
#[path = "early_tests.rs"]
mod tests;
