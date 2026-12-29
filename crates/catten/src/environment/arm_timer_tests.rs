use super::*;

fn seal(bytes: &mut [u8]) {
    let len = bytes.len() as u32;
    bytes[4..8].copy_from_slice(&len.to_le_bytes());
    bytes[9] = 0;
    bytes[9] = 0u8.wrapping_sub(bytes.iter().fold(0u8, |s, b| s.wrapping_add(*b)));
}

fn table(revision: u8, intid: u32, flags: u32) -> Vec<u8> {
    let mut bytes = vec![
        0;
        if revision == 2 {
            96
        } else {
            104
        }
    ];
    bytes[..4].copy_from_slice(b"GTDT");
    bytes[8] = revision;
    bytes[64..68].copy_from_slice(&intid.to_le_bytes());
    bytes[68..72].copy_from_slice(&flags.to_le_bytes());
    seal(&mut bytes);
    bytes
}

#[test]
fn gtdt_captures_level_ppi_polarity_and_always_on_without_fixed_vector() {
    for revision in [2, 3] {
        for intid in 16..32 {
            for flags in [0, 2, 4, 6] {
                let description = Description::from_gtdt(&table(revision, intid, flags)).unwrap();
                assert_eq!(
                    description,
                    Description {
                        intid,
                        active_low: flags & 2 != 0,
                        always_on: flags & 4 != 0
                    }
                );
                assert!(description.accepts_dispatch(intid));
                assert!(!description.accepts_dispatch(intid + 1));
            }
        }
    }
}

#[test]
fn gtdt_truncation_checksums_versions_and_interrupts_reject() {
    let original = table(3, 27, 4);
    for length in 0..original.len() {
        assert!(Description::from_gtdt(&original[..length]).is_err());
    }
    for offset in [0, 4, 9, 40] {
        let mut bytes = original.clone();
        bytes[offset] ^= 1;
        assert_eq!(Description::from_gtdt(&bytes), Err(Error::Table));
    }
    for revision in [0, 1, 4, 255] {
        assert_eq!(Description::from_gtdt(&table(revision, 27, 0)), Err(Error::Unsupported));
    }
    for intid in [0, 15, 32, 27 + 65536, u32::MAX] {
        assert_eq!(Description::from_gtdt(&table(3, intid, 0)), Err(Error::Interrupt));
    }
    for flags in [1, 3, 8, u32::MAX] {
        assert_eq!(Description::from_gtdt(&table(3, 27, flags)), Err(Error::Interrupt));
    }
}

#[test]
fn ignored_platform_timers_still_require_complete_outer_array() {
    let mut bytes = table(3, 27, 4);
    bytes[88..92].copy_from_slice(&2u32.to_le_bytes());
    bytes[92..96].copy_from_slice(&104u32.to_le_bytes());
    let mut watchdog = vec![0; 28];
    watchdog[..3].copy_from_slice(&[1, 28, 0]);
    bytes.extend_from_slice(&watchdog);
    bytes.extend_from_slice(&[0x80, 4, 0, 0]);
    seal(&mut bytes);
    assert!(Description::from_gtdt(&bytes).is_ok());
    for (offset, value) in [(88, 1u32), (88, 257), (92, 0), (92, u32::MAX), (92, 103)] {
        let mut changed = bytes.clone();
        changed[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
        seal(&mut changed);
        assert_eq!(Description::from_gtdt(&changed), Err(Error::Table));
    }
    for length in [0, 3, 27, 255] {
        let mut changed = bytes.clone();
        changed[105] = length;
        seal(&mut changed);
        assert_eq!(Description::from_gtdt(&changed), Err(Error::Table));
    }
    let mut extra = table(3, 27, 0);
    extra.push(0);
    seal(&mut extra);
    assert_eq!(Description::from_gtdt(&extra), Err(Error::Table));
}

#[test]
fn architectural_counter_rate_must_fit_the_frequency_field() {
    for frequency in [0, u32::MAX as u64 + 1, u64::MAX] {
        assert_eq!(counter_period_ps(frequency), Err(Error::Frequency));
    }
    assert_eq!(counter_period_ps(62_500_000), Ok(16000));
    assert_eq!(counter_period_ps(1), Ok(1_000_000_000_000));
    assert!(counter_period_ps(u32::MAX.into()).unwrap() > 0);
}
