use super::*;

fn seal(bytes: &mut [u8]) {
    let length = bytes.len() as u32;
    bytes[4..8].copy_from_slice(&length.to_le_bytes());
    bytes[9] = 0;
    bytes[9] = 0u8.wrapping_sub(bytes.iter().fold(0u8, |s, b| s.wrapping_add(*b)));
}

fn table(major: u8, minor: u8, flags: u16) -> Vec<u8> {
    let mut bytes = vec![
        0;
        if major == 5 {
            268
        } else {
            276
        }
    ];
    bytes[..4].copy_from_slice(b"FACP");
    bytes[8] = major;
    bytes[131] = minor;
    bytes[129..131].copy_from_slice(&flags.to_le_bytes());
    bytes[112..116].copy_from_slice(&(1u32 << 20).to_le_bytes());
    seal(&mut bytes);
    bytes
}

#[test]
fn known_fadt_versions_select_only_the_advertised_conduit() {
    for (major, minor) in [(5, 1), (6, 0), (6, 6)] {
        assert_eq!(psci_conduit(&table(major, minor, 1)), Ok(PsciConduit::Smc));
        assert_eq!(psci_conduit(&table(major, minor, 3)), Ok(PsciConduit::Hvc));
    }
}

#[test]
fn whole_table_signature_checksum_versions_and_every_truncation_reject() {
    let bytes = table(6, 6, 3);
    for length in 0..bytes.len() {
        assert!(psci_conduit(&bytes[..length]).is_err());
    }
    for offset in [0, 4, 9, 40] {
        let mut bad = bytes.clone();
        bad[offset] ^= 1;
        assert_eq!(psci_conduit(&bad), Err(Error::Table));
    }
    for (major, minor) in [(0, 0), (4, 0), (5, 0), (7, 0)] {
        assert_eq!(psci_conduit(&table(major, minor, 3)), Err(Error::Unsupported));
    }
    let mut short = table(5, 1, 3);
    short[8] = 6;
    seal(&mut short);
    assert_eq!(psci_conduit(&short), Err(Error::Unsupported));
    let mut trailing = bytes;
    trailing.push(0);
    assert_eq!(psci_conduit(&trailing), Err(Error::Table));
}

#[test]
fn absent_psci_reserved_flags_and_full_acpi_hardware_reject() {
    for flags in [0, 2, 4, 5, 7, u16::MAX] {
        assert_eq!(psci_conduit(&table(6, 6, flags)), Err(Error::Unsupported));
    }
    let mut bytes = table(6, 6, 3);
    bytes[112..116].fill(0);
    seal(&mut bytes);
    assert_eq!(psci_conduit(&bytes), Err(Error::Unsupported));
}
