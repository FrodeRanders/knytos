//! Non-allocating ACPI table discovery.
//!
//! The kernel heap is not available during the earliest boot (the PL011 UART
//! console is initialized before the kernel allocator), so these lookups walk
//! the XSDT directly without allocating. They derive device base addresses that
//! were previously hardcoded to the QEMU `virt` geometry, so the kernel can boot
//! on other ACPI machines (e.g. QEMU `sbsa-ref`, or real ARM servers) where the
//! GIC and UART live at different physical addresses.

#![allow(dead_code)]

#[cfg(target_arch = "aarch64")]
use crate::environment::acpi::SdtHeader;
use crate::{
    environment::acpi::get_xsdp,
    memory::{
        PAddr,
        physical::PhysicalAddress,
    },
};

/// Capture the required Arm firmware conduit on the BSP; shutdown must not
/// reparse mutable firmware or infer a replacement SMC/HVC path.
#[cfg(target_arch = "aarch64")]
pub(crate) fn prepare_psci() {
    let conduit = PSCI_CONDUIT.call_once(|| {
        let bytes = early_singleton(*b"FACP")
            .expect("invalid required FADT discovery")
            .expect("required FADT missing");
        super::fadt::psci_conduit(bytes).expect("required PSCI firmware profile rejected")
    });
    crate::logln!("[acpi-fadt] captured PSCI conduit={:?}", conduit);
}

#[cfg(target_arch = "aarch64")]
static PSCI_CONDUIT: spin::Once<super::fadt::PsciConduit> = spin::Once::new();

#[cfg(target_arch = "aarch64")]
pub(crate) fn psci_conduit() -> super::fadt::PsciConduit {
    *PSCI_CONDUIT.get().expect("PSCI conduit was not captured on BSP")
}

/// Retained trusted firmware backing, with physical/header bounds checked before
/// constructing the complete slice. Does not authenticate a mapping or device.
fn early_table(address: u64) -> Result<&'static [u8], super::early::Error> {
    let mask = *crate::cpu::isa::memory::address::PADDR_MASK as u64;
    super::early::physical_span(address, 36, mask)?;
    let pointer = unsafe { PAddr::from(address).into_hhdm_ptr::<u8>() };
    let length = unsafe { pointer.add(4).cast::<u32>().read_unaligned() } as usize;
    if !(36..=super::early::MAX_TABLE).contains(&length) {
        return Err(super::early::Error::Table);
    }
    super::early::physical_span(address, length, mask)?;
    Ok(unsafe { core::slice::from_raw_parts(pointer, length) })
}

/// The early console cannot allocate the heap-backed catalog. Validate the
/// complete bounded root and singleton selection without logging/reentrancy.
pub(crate) fn early_singleton(
    signature: [u8; 4],
) -> Result<Option<&'static [u8]>, super::early::Error> {
    let pointer = get_xsdp().ok_or(super::early::Error::Unavailable)?;
    let rsdp = unsafe { core::slice::from_raw_parts(pointer.as_ptr().cast::<u8>(), 36) };
    super::early::singleton(
        rsdp,
        signature,
        *crate::cpu::isa::memory::address::PADDR_MASK as u64,
        early_table,
    )
}

#[cfg(target_arch = "aarch64")]
static SERIAL_DESCRIPTION: spin::Once<
    Result<Option<crate::environment::serial_port::SerialPort>, super::early::Error>,
> = spin::Once::new();

/// Optional immutable console description, captured once before heap startup.
/// Missing, malformed and unsupported inputs all leave the console disabled;
/// none authorizes a guessed register address or IRQ.
#[cfg(target_arch = "aarch64")]
pub fn spcr_console_uart()
-> Result<Option<crate::environment::serial_port::SerialPort>, super::early::Error> {
    *SERIAL_DESCRIPTION.call_once(|| {
        let Some(bytes) = early_singleton(*b"SPCR")? else {
            return Ok(None);
        };
        crate::environment::serial_port::SerialPort::from_spcr(
            bytes,
            *crate::cpu::isa::memory::address::PADDR_MASK as u64,
        )
        .map(Some)
        .ok_or(super::early::Error::Unsupported)
    })
}

/// Capture the complete GIC profile once on the BSP, before AP startup.
#[cfg(target_arch = "aarch64")]
pub(crate) fn prepare_gic_discovery() {
    let resources = GIC_RESOURCES.call_once(|| {
        let tables = super::super::find_table_type(super::super::AcpiTableType::MADT)
            .map_err(|_| super::madt::gic::Error::Missing)?;
        if tables.len() != 1 {
            return Err(super::madt::gic::Error::Duplicate);
        }
        // Current firmware backing is trusted and retained for the boot
        // lifetime. Bound the full table before creating a slice; the parser
        // validates signature, declared length, checksum and every entry.
        let pointer = unsafe { tables[0].into_hhdm_ptr::<SdtHeader>() };
        let header = unsafe { pointer.read_unaligned() };
        let length = header.length;
        if !(44..=super::super::MAX_ACPI_TABLE_LEN).contains(&length) {
            return Err(super::madt::gic::Error::Table);
        }
        let bytes = unsafe { core::slice::from_raw_parts(pointer.cast::<u8>(), length as usize) };
        super::madt::gic::parse(bytes, *crate::cpu::isa::memory::address::PADDR_MASK as u64)
    });
    let resources = resources.as_ref().expect("required ACPI GIC profile rejected");
    crate::logln!(
        "[acpi-gic] captured distributor={:#x} ITS={:?} MSI={:?}",
        resources.distributor.base,
        resources.its,
        resources.msi
    );
}

#[cfg(target_arch = "aarch64")]
static GIC_RESOURCES: spin::Once<Result<super::madt::gic::Resources, super::madt::gic::Error>> =
    spin::Once::new();

#[cfg(target_arch = "aarch64")]
pub(crate) fn gic_resources() -> &'static super::madt::gic::Resources {
    GIC_RESOURCES
        .get()
        .expect("GIC discovery was not prepared on BSP")
        .as_ref()
        .expect("required ACPI GIC profile rejected")
}

/// Complete required x86 MADT profile, without first-wins or address defaults.
#[cfg(target_arch = "x86_64")]
pub(crate) fn ioapic_descriptor() -> super::madt::ioapic::Descriptor {
    let bytes = early_singleton(*b"APIC")
        .expect("invalid required MADT discovery")
        .expect("required MADT missing");
    super::madt::ioapic::parse(bytes, *crate::cpu::isa::memory::address::PADDR_MASK as u64)
        .expect("required IOAPIC profile rejected")
}
