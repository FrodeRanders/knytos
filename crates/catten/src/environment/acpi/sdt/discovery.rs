//! Non-allocating ACPI table discovery.
//!
//! The kernel heap is not available during the earliest boot (the PL011 UART
//! console is initialized before the kernel allocator), so these lookups walk
//! the XSDT directly without allocating. They derive device base addresses that
//! were previously hardcoded to the QEMU `virt` geometry, so the kernel can boot
//! on other ACPI machines (e.g. QEMU `sbsa-ref`, or real ARM servers) where the
//! GIC and UART live at different physical addresses.

#![allow(dead_code)]

use core::mem::size_of;

use crate::{
    environment::acpi::{
        SdtHeader,
        get_xsdp,
    },
    memory::{
        PAddr,
        physical::PhysicalAddress,
    },
};

/// Firmware conduit used for Arm PSCI calls.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum PsciConduit {
    Smc,
    Hvc,
}

/// Walk the XSDT and return the physical address of the first table whose
/// four-character signature matches `signature`.
pub fn find_table_physical(signature: [u8; 4]) -> Option<u64> {
    let xsdp = get_xsdp()?;
    let xsdt_addr = unsafe { (*xsdp.as_ptr()).xsdt_address };
    if xsdt_addr == 0 {
        crate::logln!("[acpi-discovery] XSDP has no XSDT address");
        return None;
    }
    let xsdt: &SdtHeader = unsafe { &*PAddr::from(xsdt_addr).into_hhdm_ptr::<SdtHeader>() };
    if !xsdt.validate() {
        crate::logln!("[acpi-discovery] XSDT checksum invalid");
        return None;
    }
    let data_len = (xsdt.length as usize)
        .saturating_sub(size_of::<SdtHeader>())
        .min(crate::environment::acpi::MAX_ACPI_TABLE_LEN as usize);
    let entry_count = data_len / size_of::<u64>();
    let entries =
        unsafe { (PAddr::from(xsdt_addr) + size_of::<SdtHeader>()).into_hhdm_ptr::<u64>() };
    for i in 0..entry_count {
        let table_addr = unsafe { entries.add(i).read_unaligned() };
        if table_addr == 0 {
            continue;
        }
        let header: &SdtHeader = unsafe { &*PAddr::from(table_addr).into_hhdm_ptr::<SdtHeader>() };
        if header.signature == signature {
            return Some(table_addr);
        }
    }
    None
}

/// Return the PSCI conduit advertised by the FADT's Arm boot architecture
/// flags.
///
/// ACPI 5.1 and later place the 16-bit Arm boot architecture field at byte
/// 129. Bit 0 states that the platform is PSCI compliant; bit 1 selects HVC
/// instead of SMC. Reading this firmware contract matters because QEMU
/// `virt` and server firmware such as TF-A need not expose the same conduit.
pub fn fadt_psci_conduit() -> Option<PsciConduit> {
    const ARM_BOOT_ARCH_OFFSET: u64 = 129;
    const ARM_BOOT_ARCH_SIZE: u32 = 2;
    const PSCI_COMPLIANT: u16 = 1 << 0;
    const PSCI_USE_HVC: u16 = 1 << 1;

    let fadt = find_table_physical(*b"FACP")?;
    let header: &SdtHeader = unsafe { &*PAddr::from(fadt).into_hhdm_ptr::<SdtHeader>() };
    if !header.validate() || header.length < ARM_BOOT_ARCH_OFFSET as u32 + ARM_BOOT_ARCH_SIZE {
        return None;
    }
    let flags = unsafe {
        (PAddr::from(fadt + ARM_BOOT_ARCH_OFFSET).into_hhdm_ptr::<u16>()).read_unaligned()
    };
    if flags & PSCI_COMPLIANT == 0 {
        None
    } else if flags & PSCI_USE_HVC != 0 {
        Some(PsciConduit::Hvc)
    } else {
        Some(PsciConduit::Smc)
    }
}

/// The UART base address published by the SPCR (Serial Port Console
/// Redirection) table, if ACPI is present.
///
/// Layout: `SdtHeader` (36) + `InterfaceType` (1) + reserved (3) + a
/// [`GenericAddressStructure`](super::GenericAddressStructure) whose 64-bit
/// `address` field lives at byte 4 of the GAS.
pub fn spcr_uart_base() -> Option<u64> {
    const SPCR_GAS_OFFSET: u64 = 36 + 1 + 3; // SdtHeader + InterfaceType + reserved
    const GAS_ADDRESS_OFFSET: u64 = 4;
    let spcr = find_table_physical(*b"SPCR")?;
    let header: &SdtHeader = unsafe { &*PAddr::from(spcr).into_hhdm_ptr::<SdtHeader>() };
    if !header.validate() || header.length < (SPCR_GAS_OFFSET + GAS_ADDRESS_OFFSET + 8) as u32 {
        return None;
    }
    let addr = spcr + SPCR_GAS_OFFSET + GAS_ADDRESS_OFFSET;
    let base = unsafe { (PAddr::from(addr).into_hhdm_ptr::<u64>()).read_unaligned() };
    (base != 0).then_some(base)
}

/// The advertised firmware console cannot be safely driven by this kernel.
#[derive(Clone, Copy, Debug)]
pub struct UnsupportedSerialPort;

/// Preserve the UART interface and GAS access width, not just its base address.
/// `Ok(None)` means no SPCR; an invalid/unsupported advertised console is an
/// error and must not authorize a fallback device access.
#[cfg(target_arch = "aarch64")]
pub fn spcr_console_uart()
-> Result<Option<crate::environment::serial_port::SerialPort>, UnsupportedSerialPort> {
    let Some(address) = find_table_physical(*b"SPCR") else {
        return Ok(None);
    };
    let header = unsafe { &*PAddr::from(address).into_hhdm_ptr::<SdtHeader>() };
    let length = header.length;
    if !(80..=crate::environment::acpi::MAX_ACPI_TABLE_LEN).contains(&length) {
        return Err(UnsupportedSerialPort);
    }
    let bytes = unsafe {
        core::slice::from_raw_parts(PAddr::from(address).into_hhdm_ptr::<u8>(), length as usize)
    };
    crate::environment::serial_port::SerialPort::from_spcr(bytes)
        .map(Some)
        .ok_or(UnsupportedSerialPort)
}

/// The console UART's interrupt (a GIC SPI INTID) from the SPCR table, if
/// present. Layout: after the GAS, `InterruptType` (1) + `PCATCompatible` (1),
/// then the 32-bit `Interrupt` field.
pub fn spcr_uart_irq() -> Option<u32> {
    const SPCR_INTERRUPT_OFFSET: u64 = 36 + 1 + 3 + 12 + 1 + 1;
    let spcr = find_table_physical(*b"SPCR")?;
    let header: &SdtHeader = unsafe { &*PAddr::from(spcr).into_hhdm_ptr::<SdtHeader>() };
    if !header.validate() || header.length < (SPCR_INTERRUPT_OFFSET + 4) as u32 {
        return None;
    }
    let irq = unsafe {
        (PAddr::from(spcr + SPCR_INTERRUPT_OFFSET).into_hhdm_ptr::<u32>()).read_unaligned()
    };
    (irq != 0).then_some(irq)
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

/// The first I/O APIC base address and its global-system-interrupt (GSI) base
/// from the MADT. Returns `(ioapic_address, gsi_base)`.
///
/// MADT type 0x01 (I/O APIC) is a 12-byte structure: the 32-bit MMIO base at
/// offset 4 and the 32-bit GSI base at offset 8.
pub fn madt_ioapic() -> Option<(u64, u32)> {
    const IO_APIC: u8 = 0x01;
    const MADT_HEADER_SIZE: u64 = 36 + 4 + 4; // SdtHeader + LAPIC address + flags
    const ENTRY_ADDRESS_OFFSET: u64 = 4;
    const ENTRY_GSI_BASE_OFFSET: u64 = 8;

    let madt = find_table_physical(*b"APIC")?;
    let header: &SdtHeader = unsafe { &*PAddr::from(madt).into_hhdm_ptr::<SdtHeader>() };
    let end = madt + header.length as u64;
    let mut ptr = madt + MADT_HEADER_SIZE;
    while ptr < end {
        let entry = unsafe { PAddr::from(ptr).into_hhdm_ptr::<u8>() };
        let entry_type = unsafe { *entry };
        let entry_len = unsafe { *entry.add(1) } as u64;
        if entry_len == 0 || ptr + entry_len > end {
            break;
        }
        if entry_type == IO_APIC {
            let address = unsafe {
                (PAddr::from(ptr + ENTRY_ADDRESS_OFFSET).into_hhdm_ptr::<u32>()).read_unaligned()
            };
            let gsi_base = unsafe {
                (PAddr::from(ptr + ENTRY_GSI_BASE_OFFSET).into_hhdm_ptr::<u32>()).read_unaligned()
            };
            if address != 0 {
                return Some((address as u64, gsi_base));
            }
        }
        ptr += entry_len;
    }
    None
}
