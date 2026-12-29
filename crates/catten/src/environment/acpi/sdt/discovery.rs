//! Non-allocating ACPI table discovery.
//!
//! The kernel heap is not available during the earliest boot (the PL011 UART
//! console is initialized before the kernel allocator), so these lookups walk
//! the XSDT directly without allocating. They derive device base addresses that
//! were previously hardcoded to the QEMU `virt` geometry, so the kernel can boot
//! on other ACPI machines (e.g. QEMU `sbsa-ref`, or real ARM servers) where the
//! GIC and UART live at different physical addresses.

#![allow(dead_code)]

/// Capture the required Arm firmware conduit on the BSP; shutdown must not
/// reparse mutable firmware or infer a replacement SMC/HVC path.
#[cfg(target_arch = "aarch64")]
pub(crate) fn prepare_psci() {
    let conduit = PSCI_CONDUIT.call_once(|| {
        let bytes = super::super::table(*b"FACP")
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
        let Some(bytes) = super::super::table(*b"SPCR")? else {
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
        let bytes = super::super::table(*b"APIC")
            .map_err(|_| super::madt::gic::Error::Table)?
            .ok_or(super::madt::gic::Error::Missing)?;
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
    let bytes = super::super::table(*b"APIC")
        .expect("invalid required MADT discovery")
        .expect("required MADT missing");
    super::madt::ioapic::parse(bytes, *crate::cpu::isa::memory::address::PADDR_MASK as u64)
        .expect("required IOAPIC profile rejected")
}
