//! Captured ACPI tables and subsystem-specific resource parsers.
//! All consumers borrow the one immutable catalog; no physical table address
//! escapes into runtime lookup. AML namespace evaluation remains a separate gate.

use crate::logln;
pub mod aml;
#[cfg(feature = "acpi_capture_test")]
mod capture;
pub mod catalog;
pub mod resources;
pub mod routing;
pub mod sdt;
mod snapshot;
pub use sdt::early::Error;
pub const MAX_ACPI_TABLE_LEN: u32 = sdt::early::MAX_TABLE as u32;
pub const SDT_HEADER_BYTES: usize = 36;

/// BSP entry invokes this before the allocator and early Arm console exist.
pub(crate) fn capture_boot_catalog() -> Result<(), Error> {
    snapshot::capture_boot()
}

/// Prepare hardware metadata only after complete catalog publication.
pub(crate) fn prepare_boot_storage() {
    let catalog = snapshot::get().expect("ACPI catalog capture rejected");
    logln!(
        "[acpi-catalog] captured {} tables in {} immutable bytes",
        catalog.count(),
        catalog.bytes_used()
    );
    #[cfg(feature = "acpi_capture_test")]
    capture::write(
        || catalog.iter(),
        |line| {
            logln!("{line}");
            Ok(())
        },
    )
    .expect("ACPI fixture capture failed");
    #[cfg(target_arch = "x86_64")]
    crate::cpu::isa::interrupts::device_irq::prepare_boot_storage();
    #[cfg(target_arch = "aarch64")]
    {
        sdt::discovery::prepare_psci();
        sdt::discovery::prepare_gic_discovery();
        sdt::iort::prepare_boot_discovery();
    }
}

pub(crate) fn table(signature: [u8; 4]) -> Result<Option<&'static [u8]>, Error> {
    snapshot::get()?.singleton(signature)
}

pub(crate) fn tables(signature: [u8; 4]) -> Result<impl Iterator<Item = &'static [u8]>, Error> {
    Ok(snapshot::get()?.tables(signature).map(|table| table.bytes))
}

pub fn print_table_map() {
    logln!("ACPI captured table catalog:");
    for table in snapshot::get().expect("ACPI catalog not captured").iter() {
        let signature = core::str::from_utf8(&table.signature).unwrap_or("????");
        logln!("  {} source={:#x} bytes={}", signature, table.source, table.bytes.len());
    }
}
