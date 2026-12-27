#![cfg_attr(target_os = "uefi", no_std)]
#![cfg_attr(target_os = "uefi", no_main)]
#[cfg(not(target_os = "uefi"))]
fn main() {
    panic!("boot sentinel requires a UEFI target");
}
#[cfg(target_os = "uefi")]
#[uefi::entry]
fn main() -> uefi::Status {
    uefi::helpers::init().unwrap();
    uefi::println!("KNYTOS_BOOT_SENTINEL entered");
    uefi::runtime::reset(uefi::runtime::ResetType::SHUTDOWN, uefi::Status::SUCCESS, None);
    // Terminal policy if firmware refuses shutdown. Never return to another boot path.
    loop {
        core::hint::spin_loop();
    }
}
