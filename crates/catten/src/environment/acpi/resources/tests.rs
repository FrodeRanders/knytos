use super::*;

fn template(mut bytes: Vec<u8>) -> Vec<u8> {
    bytes.extend([0x79, 0]);
    bytes
}

fn large(tag: u8, payload: &[u8]) -> Vec<u8> {
    let mut result = vec![tag];
    result.extend((payload.len() as u16).to_le_bytes());
    result.extend(payload);
    result
}

fn memory(base: u32, length: u32) -> Vec<u8> {
    let mut payload = vec![1];
    payload.extend(base.to_le_bytes());
    payload.extend(length.to_le_bytes());
    large(0x86, &payload)
}

fn window(width: usize, kind: u8, flags: u8, fields: [u64; 5]) -> Vec<u8> {
    let mut payload = vec![kind, 0x0c, flags];
    for field in fields {
        payload.extend(&field.to_le_bytes()[..width]);
    }
    large(
        match width {
            2 => 0x88,
            4 => 0x87,
            8 => 0x8a,
            _ => unreachable!(),
        },
        &payload,
    )
}

fn reject(bytes: &[u8], kind: ErrorKind) {
    let result = parse(bytes);
    assert!(result.is_err(), "unexpected accepted resources: {result:?}");
    assert_eq!(result.unwrap_err().kind, kind);
}

#[test]
fn end_tag_is_complete_unique_and_terminal() {
    assert!(parse(&[0x79, 0]).unwrap().is_empty());
    reject(&[], ErrorKind::MissingEndTag);
    reject(&memory(0x1000, 0x100), ErrorKind::MissingEndTag);
    for bytes in [&[0x78][..], &[0x7a, 0, 0], &[0x7f, 0, 0, 0, 0, 0, 0, 0]] {
        reject(bytes, ErrorKind::DescriptorLength);
    }
    for suffix in [&[0][..], &[0x79, 0], &memory(0x1000, 1)] {
        let mut bytes = vec![0x79, 0];
        bytes.extend(suffix);
        reject(&bytes, ErrorKind::TrailingData);
    }
}

#[test]
fn checksum_is_checked_when_supplied_and_zero_is_explicitly_optional() {
    let mut bytes = template(memory(0x1000, 0x100));
    assert_eq!(parse(&bytes).unwrap().len(), 1);
    let checksum = 0u8.wrapping_sub(bytes.iter().fold(0u8, |sum, b| sum.wrapping_add(*b)));
    assert_ne!(checksum, 0);
    *bytes.last_mut().unwrap() = checksum;
    assert!(parse(&bytes).is_ok());
    bytes[4] ^= 1;
    reject(&bytes, ErrorKind::Checksum);
}

#[test]
fn every_truncated_prefix_rejects_without_a_published_owner() {
    let mut bytes = memory(0x1000, 0x100);
    bytes.extend(large(0x89, &[1, 1, 35, 0, 0, 0]));
    let bytes = template(bytes);
    assert_eq!(parse(&bytes).unwrap().len(), 2);
    for end in 0..bytes.len() {
        assert!(parse(&bytes[..end]).is_err(), "prefix {end}");
    }
    for bytes in [&[0x86][..], &[0x86, 0xff], &[0x86, 0xff, 0xff], &[0x47, 1]] {
        reject(bytes, ErrorKind::Truncated);
    }
}

#[test]
fn fixed_memory_retains_write_hint_and_checks_full_32_bit_span() {
    let parsed = parse(&template(memory(0xffff_f000, 0x1000))).unwrap();
    let Resource::Address(address) = *parsed.iter().next().unwrap() else {
        panic!()
    };
    assert_eq!(
        address.bus,
        Span {
            base: 0xffff_f000,
            length: 0x1000
        }
    );
    assert_eq!(
        address.kind,
        AddressKind::Memory {
            writable: true,
            hint: MemoryHint::Unspecified
        }
    );
    assert_eq!(address.bus, address.translated);
    assert_eq!(address.usage, Usage::Consumer);
    reject(&template(memory(u32::MAX, 2)), ErrorKind::Range);
    reject(&template(memory(0x1000, 0)), ErrorKind::Range);
    let mut read_only = memory(0x1000, 1);
    read_only[3] = 0;
    assert!(matches!(
        parse(&template(read_only)).unwrap().iter().next(),
        Some(Resource::Address(Address {
            kind: AddressKind::Memory {
                writable: false,
                ..
            },
            ..
        }))
    ));
    let mut bad = memory(0x1000, 1);
    bad[3] = 2;
    reject(&template(bad), ErrorKind::Reserved);
    reject(&template(large(0x86, &[0; 8])), ErrorKind::DescriptorLength);
    reject(&template(large(0x86, &[0; 10])), ErrorKind::DescriptorLength);
}

#[test]
fn address_widths_roles_hints_and_translations_survive_parsing() {
    for width in [2, 4, 8] {
        for flags in 0..8 {
            let mut raw = window(width, 0, flags, [0, 0x1000, 0x10ff, 0x4000, 0x100]);
            raw[4] |= 1;
            let parsed = parse(&template(raw)).unwrap();
            let Resource::Address(address) = *parsed.iter().next().unwrap() else {
                panic!()
            };
            assert_eq!(address.width, (width * 8) as u8);
            assert_eq!(address.usage, Usage::Consumer);
            assert_eq!(
                address.translated,
                Span {
                    base: 0x5000,
                    length: 0x100
                }
            );
            assert_eq!(address.translation, 0x4000);
            assert_eq!(
                address.kind,
                AddressKind::Memory {
                    writable: flags & 1 != 0,
                    hint: [
                        MemoryHint::NonCacheable,
                        MemoryHint::LegacyCacheable,
                        MemoryHint::LegacyWriteCombining,
                        MemoryHint::Prefetchable
                    ][usize::from(flags >> 1)],
                }
            );
        }
    }
    assert!(parse(&template(window(2, 2, 0, [0, 0, 255, 0, 256]))).is_ok());
    for fields in [[0, 0, 256, 0, 257], [0, 0, 255, 1, 256]] {
        reject(&template(window(2, 2, 0, fields)), ErrorKind::UnsupportedConfiguration);
    }
}

#[test]
fn full_width_last_byte_is_valid_but_any_wrapping_or_partial_window_rejects() {
    assert!(parse(&template(window(8, 0, 1, [0, u64::MAX, u64::MAX, 0, 1]))).is_ok());
    for fields in [
        [0, u64::MAX, u64::MAX, 0, 2],
        [0, 1, 1, u64::MAX, 1],
        [0, 0, 1, u64::MAX, 2],
        [0, 10, 9, 0, 1],
        [0, 0x1000, 0x1fff, 0, 0x100],
        [0, 0, 0, 0, 0],
    ] {
        reject(&template(window(8, 0, 1, fields)), ErrorKind::Range);
    }
}

#[test]
fn nonfixed_subtractive_typed_translation_and_source_tails_are_not_flattened() {
    let good = window(4, 0, 1, [0, 0x1000, 0x10ff, 0, 0x100]);
    for flags in [0, 4, 8, 0x0e] {
        let mut bytes = good.clone();
        bytes[4] = flags;
        reject(&template(bytes), ErrorKind::UnsupportedConfiguration);
    }
    let mut reserved = good.clone();
    reserved[4] |= 0x10;
    reject(&template(reserved), ErrorKind::Reserved);
    for (kind, flags) in
        [(0, 8), (0, 0x20), (1, 0), (1, 0x13), (1, 0x23), (2, 1), (3, 0), (0xc0, 0)]
    {
        reject(
            &template(window(4, kind, flags, [0, 0x1000, 0x10ff, 0, 0x100])),
            ErrorKind::UnsupportedConfiguration,
        );
    }
    reject(
        &template(window(4, 0, 1, [0xff, 0x1000, 0x10ff, 0, 0x100])),
        ErrorKind::UnsupportedConfiguration,
    );
    let mut payload = good[3..].to_vec();
    payload.extend([0, b'X', 0]);
    reject(&template(large(0x87, &payload)), ErrorKind::UnsupportedConfiguration);
    reject(&template(large(0x87, &payload[..22])), ErrorKind::DescriptorLength);
}

#[test]
fn io_requires_a_fixed_decode16_extent_and_preserves_consumer_role() {
    let raw = [0x47, 1, 0xf8, 0x0c, 0xf8, 0x0c, 1, 8];
    let parsed = parse(&template(raw.to_vec())).unwrap();
    let Resource::Address(address) = *parsed.iter().next().unwrap() else {
        panic!()
    };
    assert_eq!(address.kind, AddressKind::Io);
    assert_eq!(
        address.bus,
        Span {
            base: 0xcf8,
            length: 8
        }
    );
    for (offset, value, kind) in [
        (1, 0, ErrorKind::UnsupportedConfiguration),
        (1, 3, ErrorKind::Reserved),
        (4, 0xf9, ErrorKind::UnsupportedConfiguration),
        (6, 3, ErrorKind::UnsupportedConfiguration),
        (6, 16, ErrorKind::UnsupportedConfiguration),
        (7, 0, ErrorKind::Range),
    ] {
        let mut bad = raw;
        bad[offset] = value;
        reject(&template(bad.to_vec()), kind);
    }
    reject(&template(vec![0x47, 1, 0xff, 0xff, 0xff, 0xff, 1, 2]), ErrorKind::Range);
}

#[test]
fn legacy_irq_is_not_guessed_to_be_a_gsi_and_defaults_to_high_edge() {
    let parsed = parse(&template(vec![0x22, 0, 2])).unwrap();
    assert_eq!(
        parsed.iter().next(),
        Some(&Resource::Interrupt(Interrupt {
            number: InterruptNumber::Isa(9),
            trigger: Trigger::Edge,
            polarity: Polarity::High,
            shared: false,
            wake_capable: false,
        }))
    );
    let parsed = parse(&template(vec![0x23, 0, 2, 0x38])).unwrap();
    assert_eq!(
        parsed.iter().next(),
        Some(&Resource::Interrupt(Interrupt {
            number: InterruptNumber::Isa(9),
            trigger: Trigger::Level,
            polarity: Polarity::Low,
            shared: true,
            wake_capable: true,
        }))
    );
    for flags in [0, 9, 0x40, 0x81, 3] {
        reject(&template(vec![0x23, 0, 2, flags]), ErrorKind::UnsupportedConfiguration);
    }
    for mask in [0, 3, 0xffff] {
        let mut raw = vec![0x22];
        raw.extend((mask as u16).to_le_bytes());
        reject(&template(raw), ErrorKind::UnsupportedConfiguration);
    }
}

#[test]
fn extended_irq_retains_all_supported_electrical_flags() {
    for flags in (1..32).step_by(2) {
        let parsed = parse(&template(large(0x89, &[flags, 1, 35, 0, 0, 0]))).unwrap();
        assert_eq!(
            parsed.iter().next(),
            Some(&Resource::Interrupt(Interrupt {
                number: InterruptNumber::Global(35),
                trigger: if flags & 2 != 0 {
                    Trigger::Edge
                } else {
                    Trigger::Level
                },
                polarity: if flags & 4 != 0 {
                    Polarity::Low
                } else {
                    Polarity::High
                },
                shared: flags & 8 != 0,
                wake_capable: flags & 0x10 != 0,
            }))
        );
    }
}

#[test]
fn interrupt_alternatives_producers_reserved_bits_and_namespace_tails_reject() {
    for (payload, error) in [
        (vec![1], ErrorKind::DescriptorLength),
        (vec![1, 2, 35, 0, 0, 0], ErrorKind::DescriptorLength),
        (vec![1, 0], ErrorKind::UnsupportedConfiguration),
        (vec![0, 1, 35, 0, 0, 0], ErrorKind::UnsupportedConfiguration),
        (vec![0x21, 1, 35, 0, 0, 0], ErrorKind::Reserved),
        (vec![1, 2, 35, 0, 0, 0, 36, 0, 0, 0], ErrorKind::UnsupportedConfiguration),
        (vec![1, 1, 35, 0, 0, 0, 0, b'X', 0], ErrorKind::UnsupportedConfiguration),
    ] {
        reject(&template(large(0x89, &payload)), error);
    }
}

#[test]
fn late_conflicts_reject_even_when_attributes_or_roles_differ() {
    for mut duplicate in [memory(0x1080, 0x100), memory(0x1000, 0x100)] {
        duplicate[3] = 0;
        let mut raw = memory(0x1000, 0x100);
        raw.extend(duplicate);
        reject(&template(raw), ErrorKind::Conflict);
    }
    let mut raw = memory(0x1000, 0x100);
    raw.extend(window(4, 0, 3, [0, 0, 0xff, 0x1000, 0x100]));
    reject(&template(raw), ErrorKind::Conflict);
    let mut raw = memory(0x1000, 0x100);
    raw.extend(memory(0x1100, 0x100));
    raw.extend(window(4, 1, 3, [0, 0x1000, 0x10ff, 0, 0x100]));
    assert_eq!(parse(&template(raw)).unwrap().len(), 3);
    let mut raw = large(0x89, &[1, 1, 35, 0, 0, 0]);
    raw.extend(large(0x89, &[0x1f, 1, 35, 0, 0, 0]));
    reject(&template(raw), ErrorKind::Conflict);
    // Namespace/controller reconciliation, not the parser, translates ISA IRQs.
    let mut raw = vec![0x22, 0, 2];
    raw.extend(large(0x89, &[1, 1, 9, 0, 0, 0]));
    assert_eq!(parse(&template(raw)).unwrap().len(), 2);
}

#[test]
fn every_unknown_tag_and_dependent_alternative_rejects_a_valid_prefix() {
    for tag in 0..=u8::MAX {
        if matches!(tag, 0x22 | 0x23 | 0x47 | 0x86..=0x8a | 0x78..=0x7f) {
            continue;
        }
        let mut raw = memory(0x1000, 0x100);
        if tag & 0x80 == 0 {
            raw.push(tag);
            raw.extend(vec![0; usize::from(tag & 7)]);
        } else {
            raw.extend([tag, 0, 0]);
        }
        let offset = memory(0x1000, 0x100).len();
        assert_eq!(
            parse(&template(raw)),
            Err(Error {
                offset,
                kind: ErrorKind::UnsupportedDescriptor(tag)
            })
        );
    }
}

#[test]
fn input_and_result_capacity_are_finite_without_prefix_success() {
    reject(&vec![0; MAX_TEMPLATE_BYTES + 1], ErrorKind::Capacity);
    let mut raw = Vec::new();
    for i in 0..MAX_RESOURCES {
        raw.extend(memory((i * 4096) as u32, 4096));
    }
    assert_eq!(parse(&template(raw.clone())).unwrap().len(), MAX_RESOURCES);
    raw.extend(memory((MAX_RESOURCES * 4096) as u32, 4096));
    reject(&template(raw), ErrorKind::Capacity);
}

#[test]
fn descriptor_length_mutations_and_deterministic_noise_never_panic() {
    for length in 0..64 {
        for tag in [0x86, 0x87, 0x88, 0x89, 0x8a] {
            let _ = parse(&template(large(tag, &vec![0; length])));
        }
    }
    let mut seed = 0x1548_3279u32;
    for length in 0..512 {
        let mut bytes = vec![0; length];
        for byte in &mut bytes {
            seed ^= seed << 13;
            seed ^= seed >> 17;
            seed ^= seed << 5;
            *byte = seed as u8;
        }
        let _ = parse(&bytes);
    }
}
