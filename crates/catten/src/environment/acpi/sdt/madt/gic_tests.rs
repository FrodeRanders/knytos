use super::*;

const MASK: u64 = (1 << 48) - 1;

fn checksum(bytes: &mut [u8]) {
    let len = bytes.len() as u32;
    bytes[4..8].copy_from_slice(&len.to_le_bytes());
    bytes[9] = 0;
    bytes[9] = 0u8.wrapping_sub(bytes.iter().fold(0u8, |sum, byte| sum.wrapping_add(*byte)));
}

fn cpu(uid: u32, affinity: u64, base: u64) -> Vec<u8> {
    let mut entry = vec![0; 80];
    entry[..2].copy_from_slice(&[0xb, 80]);
    entry[8..12].copy_from_slice(&uid.to_le_bytes());
    entry[12] = 1;
    entry[60..68].copy_from_slice(&base.to_le_bytes());
    entry[68..76].copy_from_slice(&affinity.to_le_bytes());
    entry
}

fn device(kind: u8, base: u64) -> Vec<u8> {
    let length = match kind {
        0xc | 0xd => 24,
        0xe => 16,
        0xf => 20,
        _ => unreachable!(),
    };
    let mut entry = vec![0; length];
    entry[..2].copy_from_slice(&[kind, length as u8]);
    let offset = if kind == 0xe {
        4
    } else {
        8
    };
    entry[offset..offset + 8].copy_from_slice(&base.to_le_bytes());
    if kind == 0xc {
        entry[20] = 3;
    }
    if kind == 0xe {
        entry[12..16].copy_from_slice(&(4 * RD_BYTES as u32).to_le_bytes());
    }
    entry
}

fn table(entries: &[Vec<u8>]) -> Vec<u8> {
    let mut bytes = vec![0; 44];
    bytes[..4].copy_from_slice(b"APIC");
    bytes[8] = 5;
    for entry in entries {
        bytes.extend_from_slice(entry);
    }
    checksum(&mut bytes);
    bytes
}

fn virt() -> Vec<Vec<u8>> {
    vec![
        cpu(0, 0, 0),
        cpu(1, 1, 0),
        device(0xc, 0x800_0000),
        device(0xd, 0x802_0000),
        device(0xe, 0x80a_0000),
    ]
}

#[test]
fn complete_virt_profile_preserves_optional_resources() {
    let resources = parse(&table(&virt()), MASK).unwrap();
    assert_eq!(resources.distributor.base, 0x800_0000);
    assert_eq!(resources.msi.unwrap().span.base, 0x802_0000);
    assert_eq!(resources.msi.unwrap().spi, None);
    assert_eq!(resources.its, None);
    let mut no_msi = virt();
    no_msi.remove(3);
    assert_eq!(parse(&table(&no_msi), MASK).unwrap().msi, None);
}

#[test]
fn header_checksum_lengths_and_every_truncation_reject() {
    let original = table(&virt());
    for length in 0..original.len() {
        assert!(parse(&original[..length], MASK).is_err(), "prefix {length}");
    }
    for offset in [0, 4, 9, 40, 100] {
        let mut bytes = original.clone();
        bytes[offset] ^= 1;
        assert_eq!(parse(&bytes, MASK).unwrap_err(), Error::Table);
    }
    for kind in 0xb..=0xf {
        let minimum = match kind {
            0xb => 80,
            0xc | 0xd => 24,
            0xe => 16,
            _ => 20,
        };
        for length in 2..minimum {
            let mut entries = virt();
            let mut short = vec![0; length];
            short[..2].copy_from_slice(&[kind, length as u8]);
            entries.push(short);
            assert_eq!(parse(&table(&entries), MASK).unwrap_err(), Error::Entry);
        }
    }
    for tail in [vec![0xb], vec![0xb, 0], vec![0xb, 1], vec![0xb, 255]] {
        let mut entries = virt();
        entries.push(tail);
        assert_eq!(parse(&table(&entries), MASK).unwrap_err(), Error::Entry);
    }
}

#[test]
fn duplicates_missing_disabled_and_capacity_reject() {
    for index in 0..5 {
        let mut entries = virt();
        entries.push(entries[index].clone());
        assert!(matches!(
            parse(&table(&entries), MASK),
            Err(Error::Duplicate | Error::Unsupported)
        ));
    }
    let mut entries = virt();
    entries.retain(|entry| entry[0] != 0xc);
    assert_eq!(parse(&table(&entries), MASK).unwrap_err(), Error::Missing);
    let mut entries = virt();
    entries[0][12] = 0;
    entries[1][12] = 0;
    assert_eq!(parse(&table(&entries), MASK).unwrap_err(), Error::Missing);
    let mut entries = virt();
    entries[1][8..12].copy_from_slice(&0u32.to_le_bytes());
    assert_eq!(parse(&table(&entries), MASK).unwrap_err(), Error::Duplicate);
    let mut entries = vec![device(0xc, 0x800_0000), device(0xe, 0x80a_0000)];
    for index in 0..=MAX_CPUS {
        entries.push(cpu(index as u32, index as u64, 0));
    }
    assert_eq!(parse(&table(&entries), MASK).unwrap_err(), Error::Unsupported);
}

#[test]
fn spans_reject_zero_alignment_overflow_mask_and_aliases() {
    for kind in 0xc..=0xf {
        for base in [0, 1, 0x100_0000_0000_0000, u64::MAX - 0xffff, 0x800_0000] {
            let mut entries = virt();
            entries.retain(|entry| entry[0] != kind || kind == 0xc);
            if kind == 0xc {
                entries[2] = device(kind, base);
            } else {
                entries.push(device(kind, base));
            }
            // Same distributor base is valid only for the distributor itself.
            if kind == 0xc && base == 0x800_0000 {
                continue;
            }
            assert!(parse(&table(&entries), MASK).is_err(), "{kind:x} {base:x}");
        }
    }
    assert_eq!(Span::new(u64::MAX - 0xffff, 0x1_0000, 0x1_0000, u64::MAX), Err(Error::Address));
    for size in [0u32, 1, 0x1_0000, 0x3_0000, MAX_RANGE as u32 + RD_BYTES as u32] {
        let mut entries = virt();
        entries[4][12..16].copy_from_slice(&size.to_le_bytes());
        assert!(parse(&table(&entries), MASK).is_err());
    }
    let mut entries = virt();
    entries[2][20] = 2;
    assert_eq!(parse(&table(&entries), MASK).unwrap_err(), Error::Unsupported);
    entries[2][20] = 0;
    assert_eq!(parse(&table(&entries), MASK).unwrap_err(), Error::Unsupported);
}

#[test]
fn sparse_affinities_are_matched_inside_the_advertised_range() {
    let affinity = 0x12_0034_5607;
    let mut entries = virt();
    entries[1] = cpu(1, affinity, 0);
    let resources = parse(&table(&entries), MASK).unwrap();
    let mut reads = Vec::new();
    let resolved = resources
        .redistributor(affinity | (1 << 31), |span| {
            reads.push(span);
            Ok(if reads.len() == 3 {
                0x1234_5607 << 32
            } else {
                0
            })
        })
        .unwrap();
    assert_eq!(resolved, 0x80a_0000 + 2 * RD_BYTES);
    assert_eq!(reads.len(), 3);
    assert!(reads.iter().all(|span| span.bytes == RD_BYTES));
    let mut calls = 0;
    assert_eq!(
        resources.redistributor(99, |_| {
            calls += 1;
            Ok(0)
        }),
        Err(Error::Cpu)
    );
    assert_eq!(calls, 0);
}

#[test]
fn missing_affinity_last_frame_bad_geometry_and_read_failure_terminate() {
    let resources = parse(&table(&virt()), MASK).unwrap();
    let mut reads = 0;
    assert_eq!(
        resources.redistributor(1, |_| {
            reads += 1;
            Ok(0)
        }),
        Err(Error::Redistributor)
    );
    assert_eq!(reads, 4); // no Last bit: still cannot walk beyond the range
    reads = 0;
    assert_eq!(
        resources.redistributor(1, |_| {
            reads += 1;
            Ok(1 << 4)
        }),
        Err(Error::Redistributor)
    );
    assert_eq!(reads, 1);
    assert_eq!(resources.redistributor(1, |_| Ok(2)), Err(Error::Unsupported));
    assert_eq!(resources.redistributor(1, |_| Err(Error::Address)), Err(Error::Address));
}

#[test]
fn per_cpu_gicc_addresses_work_without_dense_layout() {
    let entries = vec![
        cpu(5, 0x101, 0x100_0000),
        cpu(9, 0x203, 0x200_0000),
        device(0xc, 0x4006_0000),
        device(0xf, 0x4408_1000),
    ];
    let resources = parse(&table(&entries), MASK).unwrap();
    assert_eq!(resources.its.unwrap().base, 0x4408_1000);
    assert_eq!(resources.msi, None);
    assert_eq!(
        resources.redistributor(0x203, |span| {
            assert_eq!(span.base, 0x200_0000);
            Ok(0x203 << 32)
        }),
        Ok(0x200_0000)
    );
    assert_eq!(resources.redistributor(0x203, |_| Ok(0)), Err(Error::Redistributor));
    for base in [0, 1, 0x100_0000, 0x101_0000, 0x4006_0000, 0x4408_1000] {
        let mut altered = entries.clone();
        altered[1] = cpu(9, 0x203, base);
        assert!(parse(&table(&altered), MASK).is_err(), "base {base:x}");
    }
    let mut with_range = entries;
    with_range.push(device(0xe, 0x800_0000));
    with_range[0][60..68].copy_from_slice(&1u64.to_le_bytes());
    assert!(parse(&table(&with_range), MASK).is_ok(), "GICR supersedes GICC base fields");
}

#[test]
fn msi_override_and_full_spi_fields_are_checked() {
    for (base, count, valid) in [
        (32u16, 1u16, true),
        (80, 64, true),
        (1019, 1, true),
        (31, 1, false),
        (32, 0, false),
        (32, 65, false),
        (1019, 2, false),
        (1104, 32, false),
    ] {
        let mut entries = virt();
        entries[3][16] = 1;
        entries[3][20..22].copy_from_slice(&count.to_le_bytes());
        entries[3][22..24].copy_from_slice(&base.to_le_bytes());
        let result = parse(&table(&entries), MASK);
        assert_eq!(result.is_ok(), valid);
        if valid {
            assert_eq!(result.unwrap().msi.unwrap().spi, Some((base.into(), count.into())));
        }
    }
    let mut entries = virt();
    entries[3][16] = 2;
    assert_eq!(parse(&table(&entries), MASK).unwrap_err(), Error::Unsupported);
}

#[test]
fn later_malformed_data_never_returns_an_earlier_usable_prefix() {
    let mut entries = virt();
    entries.push(device(0xf, 0x900_0000));
    entries.push(vec![0xf, 2]);
    assert_eq!(parse(&table(&entries), MASK).unwrap_err(), Error::Entry);
    entries.pop();
    entries.push(vec![0xaa, 4, 0, 0]);
    assert!(parse(&table(&entries), MASK).is_ok(), "bounded unknown ACPI types are extensible");
}

#[test]
fn captured_resources_do_not_borrow_mutable_table_bytes() {
    let mut bytes = table(&virt());
    let resources = parse(&bytes, MASK).unwrap();
    bytes.fill(0);
    assert_eq!(resources.distributor.base, 0x800_0000);
    assert_eq!(resources.redistributor(1, |_| Ok(1 << 32)), Ok(0x80a_0000));
}
