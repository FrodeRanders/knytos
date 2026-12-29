//! Direct CRB descriptor from the one immutable firmware catalog.
use knytos_launch::trust::installation::tpm2::crb::{
    self,
    CrbError,
};

pub(crate) fn crb_base() -> Result<u64, CrbError> {
    let bytes = crate::environment::acpi::table(*b"TPM2")
        .map_err(|_| CrbError::Profile)?
        .ok_or(CrbError::Profile)?;
    crb::acpi_crb_base(bytes, *crate::cpu::isa::memory::address::PADDR_MASK as u64 | 0xfff)
}
