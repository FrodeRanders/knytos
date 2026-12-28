//! Capture one bounded client CRB descriptor from trusted firmware backing.
use knytos_launch::trust::installation::tpm2::crb::{
    self,
    CrbError,
};

use crate::{
    cpu::isa::memory::address::PADDR_MASK,
    environment::acpi::{
        AcpiTableType,
        SdtHeader,
        find_table_type,
    },
    memory::physical::PhysicalAddress,
};
pub(crate) fn crb_base() -> Result<u64, CrbError> {
    let tables = find_table_type(AcpiTableType::TPM2).map_err(|_| CrbError::Profile)?;
    if tables.len() != 1 {
        return Err(CrbError::Profile);
    }
    let pointer = unsafe { tables[0].into_hhdm_ptr::<SdtHeader>() };
    let header = unsafe { pointer.read_unaligned() };
    if header.length != 76 {
        return Err(CrbError::Profile);
    }
    // Firmware owns this mapped table backing. Length is pinned before the
    // pure parser checks its checksum, class, method, geometry and parameters.
    let bytes = unsafe { core::slice::from_raw_parts(pointer.cast::<u8>(), 76) };
    crb::acpi_crb_base(bytes, *PADDR_MASK as u64 | 0xfff)
}
