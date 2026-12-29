//! Allocation-free singleton lookup over retained, trusted firmware backing.
//! The reader must supply mapped immutable complete tables; physical backing
//! authentication and memory-map/alias qualification remain platform duties.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Unavailable,
    Root,
    Table,
    Duplicate,
    Address,
    Unsupported,
}

pub const MAX_TABLE: usize = 65536;
const MAX_ROOT_TABLES: usize = 256;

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

/// ACPI 2+ 36-byte RSDP and one XSDT, with at most 256 complete entries.
/// Scan the whole directory: a later duplicate or invalid table rejects rather
/// than returning a valid early prefix. Unknown table signatures are allowed.
pub fn singleton<'a>(
    rsdp: &[u8],
    signature: [u8; 4],
    physical_mask: u64,
    mut read: impl FnMut(u64) -> Result<&'a [u8], Error>,
) -> Result<Option<&'a [u8]>, Error> {
    if rsdp.len() != 36
        || &rsdp[..8] != b"RSD PTR "
        || rsdp[15] < 2
        || u32::from_le_bytes(rsdp[20..24].try_into().unwrap()) != 36
        || !checksum(&rsdp[..20])
        || !checksum(rsdp)
    {
        return Err(Error::Root);
    }
    let address = u64::from_le_bytes(rsdp[24..32].try_into().unwrap());
    physical_span(address, 36, physical_mask)?;
    let xsdt = read(address)?;
    table(xsdt)?;
    physical_span(address, xsdt.len(), physical_mask)?;
    if &xsdt[..4] != b"XSDT"
        || !(xsdt.len() - 36).is_multiple_of(8)
        || (xsdt.len() - 36) / 8 > MAX_ROOT_TABLES
    {
        return Err(Error::Root);
    }
    let mut selected = None;
    for entry in xsdt[36..].as_chunks::<8>().0 {
        let address = u64::from_le_bytes(*entry);
        physical_span(address, 36, physical_mask)?;
        let bytes = read(address)?;
        table(bytes)?;
        physical_span(address, bytes.len(), physical_mask)?;
        if bytes[..4] == signature {
            if selected.is_some() {
                return Err(Error::Duplicate);
            }
            selected = Some(bytes);
        }
    }
    Ok(selected)
}

#[cfg(test)]
#[path = "early_tests.rs"]
mod tests;
