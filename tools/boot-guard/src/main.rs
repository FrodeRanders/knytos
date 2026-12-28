#![cfg_attr(target_os = "uefi", no_std)]
#![cfg_attr(target_os = "uefi", no_main)]
#[cfg(target_os = "uefi")]
extern crate alloc;
#[cfg(target_os = "uefi")]
mod files;
#[cfg(target_os = "uefi")]
mod firmware;
#[cfg(target_os = "uefi")]
mod ramdisk;
#[cfg(not(target_os = "uefi"))]
fn main() {
    panic!("boot guard requires a UEFI target");
}
#[cfg(target_os = "uefi")]
#[uefi::entry]
fn main() -> uefi::Status {
    if uefi::helpers::init().is_err() {
        firmware::stop("initialization");
    }
    uefi::println!("KNYTOS_BOOT_GUARD public-fixture");
    #[cfg(feature = "fenced-fixture")]
    firmware::guard_fenced();
    #[cfg(not(feature = "fenced-fixture"))]
    {
        if let Err(error) = firmware::guard() {
            uefi::println!("KNYTOS_BOOT_GUARD rejected {}", error);
            firmware::stop(error);
        }
        firmware::stop("returned");
    }
}
