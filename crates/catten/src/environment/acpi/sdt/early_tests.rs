use super::*;

fn seal(bytes: &mut [u8]) {
    let length = bytes.len() as u32;
    bytes[4..8].copy_from_slice(&length.to_le_bytes());
    bytes[9] = 0;
    bytes[9] = 0u8.wrapping_sub(bytes.iter().fold(0u8, |s, b| s.wrapping_add(*b)));
}

#[test]
fn rsdp_requires_complete_identity_both_checksums_and_exact_versioned_extent() {
    let mut bytes = [0; 36];
    bytes[..8].copy_from_slice(b"RSD PTR ");
    bytes[15] = 2;
    bytes[20..24].copy_from_slice(&36u32.to_le_bytes());
    bytes[24..32].copy_from_slice(&0x1000u64.to_le_bytes());
    bytes[8] = 0u8.wrapping_sub(bytes[..20].iter().fold(0u8, |s, b| s.wrapping_add(*b)));
    bytes[32] = 0u8.wrapping_sub(bytes.iter().fold(0u8, |s, b| s.wrapping_add(*b)));
    assert_eq!(xsdt_address(&bytes), Ok(0x1000));
    for length in 0..36 {
        assert!(xsdt_address(&bytes[..length]).is_err());
    }
    let mut bad = bytes;
    bad[8] ^= 1;
    bad[32] ^= 1;
    assert!(checksum(&bad));
    assert_eq!(xsdt_address(&bad), Err(Error::Root));
    for offset in [0, 8, 15, 20, 32] {
        let mut bad = bytes;
        bad[offset] ^= 1;
        assert!(xsdt_address(&bad).is_err());
    }
}

#[test]
fn complete_table_and_xsdt_geometry_never_accept_a_prefix() {
    let mut bytes = vec![0; 44];
    bytes[..4].copy_from_slice(b"XSDT");
    seal(&mut bytes);
    assert_eq!(xsdt_entries(&bytes).unwrap().len(), 1);
    for length in 0..44 {
        assert!(xsdt_entries(&bytes[..length]).is_err());
    }
    let mut bad = bytes.clone();
    bad.push(0);
    seal(&mut bad);
    assert_eq!(xsdt_entries(&bad), Err(Error::Root));
    let mut bad = vec![0; 36 + 8 * (MAX_ROOT_TABLES + 1)];
    bad[..4].copy_from_slice(b"XSDT");
    seal(&mut bad);
    assert_eq!(xsdt_entries(&bad), Err(Error::Root));
    bytes[9] ^= 1;
    assert_eq!(table(&bytes), Err(Error::Table));
    assert_eq!(table(&vec![0; MAX_TABLE + 1]), Err(Error::Table));
}

#[test]
fn physical_bounds_reject_before_wrapping() {
    for (base, len, mask) in [
        (0, 36, u64::MAX),
        (u64::MAX, 1, u64::MAX),
        (1 << 48, 36, (1 << 48) - 1),
        (0x2000, 36, 0x200f),
    ] {
        assert_eq!(physical_span(base, len, mask), Err(Error::Address));
    }
    assert_eq!(physical_span(0x2000, 4096, 0xffff), Ok(()));
}
