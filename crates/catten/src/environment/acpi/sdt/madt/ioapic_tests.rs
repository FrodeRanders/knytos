use super::*;

fn seal(bytes: &mut [u8]) {
    let length = bytes.len() as u32;
    bytes[4..8].copy_from_slice(&length.to_le_bytes());
    bytes[9] = 0;
    bytes[9] = 0u8.wrapping_sub(bytes.iter().fold(0u8, |s, b| s.wrapping_add(*b)));
}

fn entry(address: u32, gsi_base: u32) -> Vec<u8> {
    let mut entry = vec![1, 12, 2, 0];
    entry.extend_from_slice(&address.to_le_bytes());
    entry.extend_from_slice(&gsi_base.to_le_bytes());
    entry
}

fn table(entries: &[Vec<u8>]) -> Vec<u8> {
    let mut bytes = vec![0; 44];
    bytes[..4].copy_from_slice(b"APIC");
    bytes[8] = 5;
    for entry in entries {
        bytes.extend_from_slice(entry);
    }
    seal(&mut bytes);
    bytes
}

fn profile(base: u32) -> Descriptor {
    parse(&table(&[entry(0xfec0_0000, base)]), u64::MAX).unwrap()
}

#[test]
fn complete_madt_requires_exactly_one_valid_controller() {
    let expected = Descriptor {
        id: 2,
        address: 0xfec0_0000,
        gsi_base: 32,
    };
    assert_eq!(profile(32), expected);
    assert_eq!(parse(&table(&[]), u64::MAX), Err(Error::Missing));
    assert_eq!(
        parse(&table(&[entry(0xfec0_0000, 0), entry(0xfec1_0000, 24)]), u64::MAX),
        Err(Error::Duplicate)
    );
    let mut entries = vec![entry(0xfec0_0000, 0), vec![0xfe, 2]];
    assert!(parse(&table(&entries), u64::MAX).is_ok());
    entries.push(vec![1, 2]);
    assert_eq!(parse(&table(&entries), u64::MAX), Err(Error::Entry));
}

#[test]
fn every_truncation_and_short_known_entry_rejects_without_prefix_success() {
    let bytes = table(&[entry(0xfec0_0000, 0)]);
    for length in 0..bytes.len() {
        assert!(parse(&bytes[..length], u64::MAX).is_err());
    }
    for (kind, minimum) in [(0, 8), (1, 12), (2, 10), (3, 8), (4, 6), (5, 12), (9, 16), (10, 12)] {
        for length in 2..minimum {
            let mut short = vec![0; length];
            short[0] = kind;
            short[1] = length as u8;
            assert_eq!(parse(&table(&[entry(0xfec0_0000, 0), short]), u64::MAX), Err(Error::Entry));
        }
    }
    for tail in [vec![0xfe], vec![0xfe, 0], vec![0xfe, 1], vec![0xfe, 255]] {
        assert_eq!(parse(&table(&[entry(0xfec0_0000, 0), tail]), u64::MAX), Err(Error::Entry));
    }
    for offset in [0, 4, 9, 40] {
        let mut bad = bytes.clone();
        bad[offset] ^= 1;
        assert_eq!(parse(&bad, u64::MAX), Err(Error::Table));
    }
}

#[test]
fn register_window_mask_alignment_id_reserved_and_gsi_bounds_reject() {
    for address in [0, 1, 0xfec0_0004] {
        assert_eq!(parse(&table(&[entry(address, 0)]), u64::MAX), Err(Error::Address));
    }
    assert_eq!(parse(&table(&[entry(0xfec0_0000, 0)]), 0xfec0_000f), Err(Error::Address));
    for base in [256, u32::MAX] {
        assert_eq!(parse(&table(&[entry(0xfec0_0000, base)]), u64::MAX), Err(Error::Unsupported));
    }
    for (offset, value) in [(2, 16), (3, 1)] {
        let mut bytes = entry(0xfec0_0000, 0);
        bytes[offset] = value;
        assert_eq!(parse(&table(&[bytes]), u64::MAX), Err(Error::Unsupported));
    }
}

#[test]
fn hardware_identity_version_and_full_pin_register_bounds_are_captured() {
    let descriptor = profile(32);
    for version in [0x11, 0x20] {
        let range = descriptor.qualify(2 << 24, (23 << 16) | version).unwrap();
        assert_eq!(range.count(), 24);
        assert_eq!(range.pin(31), None);
        assert_eq!(range.pin(32), Some(0));
        assert_eq!(range.pin(55), Some(23));
        assert_eq!(range.pin(56), None);
        assert_eq!(range.pin(u32::MAX), None);
    }
    for (id, version) in [
        (0, 0x170020),
        (0x0200_0001, 0x170020),
        (2 << 24, 0),
        (2 << 24, u32::MAX),
        (2 << 24, 0x170120),
        (2 << 24, 120 << 16 | 0x20),
    ] {
        assert_eq!(descriptor.qualify(id, version), Err(Error::Unsupported));
    }
    assert!(profile(136).qualify(2 << 24, 119 << 16 | 0x20).is_ok());
    assert_eq!(profile(137).qualify(2 << 24, 119 << 16 | 0x20), Err(Error::Unsupported));
}
