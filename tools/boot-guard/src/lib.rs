#![no_std]
extern crate alloc;

pub mod volume;

// Public identities for this disposable fixture. No production enrollment path.
pub const CLUSTER: &[u8] = b"installation-tests";
pub const BOOTSTRAP: [u8; 32] = [
    67, 4, 107, 254, 64, 146, 179, 233, 73, 148, 234, 218, 21, 220, 194, 13, 138, 170, 7, 182, 88,
    253, 57, 84, 235, 142, 14, 251, 139, 220, 165, 222,
];

/// Restrict this chainloader to EFI applications. Firmware validates the full
/// image and signature; this bounded discriminator excludes resident drivers,
/// whose successful return does not imply application exit/unload semantics.
pub fn efi_application(image: &[u8]) -> bool {
    fn check(image: &[u8]) -> Option<bool> {
        if image.get(..2)? != b"MZ" {
            return Some(false);
        }
        let pe = u32::from_le_bytes(image.get(0x3c..0x40)?.try_into().ok()?) as usize;
        let optional = pe.checked_add(24)?;
        if image.get(pe..pe.checked_add(4)?)? != b"PE\0\0" {
            return Some(false);
        }
        let length = u16::from_le_bytes(
            image.get(pe.checked_add(20)?..pe.checked_add(22)?)?.try_into().ok()?,
        ) as usize;
        let header = image.get(optional..optional.checked_add(length)?)?;
        let magic = u16::from_le_bytes(header.get(..2)?.try_into().ok()?);
        Some(matches!(magic, 0x10b | 0x20b) && header.get(68..70)? == [10, 0])
    }
    check(image).unwrap_or(false)
}
#[cfg(test)]
mod image_tests {
    #[test]
    fn only_bounded_application_headers_are_admitted() {
        let mut image = [0; 256];
        image[..2].copy_from_slice(b"MZ");
        image[0x3c..0x40].copy_from_slice(&64u32.to_le_bytes());
        image[64..68].copy_from_slice(b"PE\0\0");
        image[84..86].copy_from_slice(&128u16.to_le_bytes());
        image[88..90].copy_from_slice(&0x20bu16.to_le_bytes());
        image[156] = 10;
        assert!(super::efi_application(&image));
        for n in 0..216 {
            assert!(!super::efi_application(&image[..n]));
        }
        for subsystem in [0, 3, 11, 12] {
            image[156] = subsystem;
            assert!(!super::efi_application(&image));
        }
        image[0x3c..0x40].copy_from_slice(&u32::MAX.to_le_bytes());
        assert!(!super::efi_application(&image));
    }
}
