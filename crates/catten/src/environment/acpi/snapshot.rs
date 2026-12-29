//! The one firmware-to-kernel copy boundary. No allocator, driver, IRQ or logger
//! is entered while claiming/copying the static boot arena.

use core::cell::UnsafeCell;

use spin::Once;

use super::{
    catalog::{
        ARENA_BYTES,
        Backing,
        Catalog,
        MAX_REGIONS,
        Region,
    },
    sdt::early::Error,
};
use crate::environment::boot_protocol::limine::{
    BASE_REVISION,
    HHDM_REQUEST,
    MEMORY_MAP_REQUEST,
    RSDP_REQUEST,
};

struct Storage {
    regions: [Region; MAX_REGIONS],
    bytes: [u8; ARENA_BYTES],
}
struct BootStorage(UnsafeCell<Storage>);
// Only BOOT.call_once's exclusive initializer ever obtains mutable access.
// Successful publication retains an immutable arena borrow for kernel lifetime;
// failure retains the partial arena and never offers retry/reset or extraction.
unsafe impl Sync for BootStorage {}
static STORAGE: BootStorage = BootStorage(UnsafeCell::new(Storage {
    regions: [Region {
        base: 0,
        length: 0,
        kind: 0,
    }; MAX_REGIONS],
    bytes: [0; ARENA_BYTES],
}));
static BOOT: Once<Result<Catalog<'static>, Error>> = Once::new();

pub(super) fn capture_boot() -> Result<(), Error> {
    BOOT.call_once(|| {
        // Revision 6 is the requested project profile. Revisions before 4 do
        // not supply the mapped ACPI-region/RSDP address contract relied on here.
        if BASE_REVISION.actual_revision() != Some(6) {
            return Err(Error::Unsupported);
        }
        let map = MEMORY_MAP_REQUEST.response().ok_or(Error::Unavailable)?;
        let entries = map.entries();
        if entries.len() > MAX_REGIONS {
            return Err(Error::Capacity);
        }
        let hhdm = HHDM_REQUEST.response().ok_or(Error::Unavailable)?.offset;
        let rsdp = RSDP_REQUEST.response().ok_or(Error::Unavailable)?.address as u64;
        let physical = rsdp.checked_sub(hhdm).ok_or(Error::Address)?;
        let mask = *crate::cpu::isa::memory::address::PADDR_MASK as u64;
        // SAFETY: this closure runs once, before AP startup. No other access to
        // STORAGE exists; the returned Catalog consumes the arena's write borrow.
        let storage = unsafe { &mut *STORAGE.0.get() };
        let backing = Backing::capture(
            &mut storage.regions,
            entries.iter().map(|entry| Region {
                base: entry.base,
                length: entry.length,
                kind: entry.type_,
            }),
            mask,
        )?;
        Catalog::capture(&mut storage.bytes, physical, mask, |address, output| {
            backing.check(address, output.len())?;
            let virtual_address = hhdm.checked_add(address).ok_or(Error::Address)?;
            virtual_address.checked_add(output.len() as u64).ok_or(Error::Address)?;
            // Limine revision 6 maps these exact classified regions WB. The
            // usable-frame allocator never adopts them. Source spans cannot
            // overlap the kernel-image arena (that class is rejected by Backing).
            unsafe {
                core::ptr::copy_nonoverlapping(
                    virtual_address as *const u8,
                    output.as_mut_ptr(),
                    output.len(),
                );
            }
            Ok(())
        })
    })
    .as_ref()
    .map(|_| ())
    .map_err(|error| *error)
}

pub(super) fn get() -> Result<&'static Catalog<'static>, Error> {
    BOOT.get().ok_or(Error::Unavailable)?.as_ref().map_err(|error| *error)
}
