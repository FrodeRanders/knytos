use super::{
    super::resources::{
        self,
        InterruptNumber,
        Polarity,
        Trigger,
    },
    *,
};

const SCOPE: &[u8] = b"\\_SB_.PCI0\0";

fn fields(device: u64, pin: u64, source: Value<'_>, index: u64) -> [Value<'_>; 4] {
    [Value::Integer((device << 16) | 0xffff), Value::Integer(pin), source, Value::Integer(index)]
}

fn parse_row(fields: &[Value<'_>]) -> Result<RoutingTable, Error> {
    parse(&Value::Package(&[Value::Package(fields)]), SCOPE)
}

fn reject(fields: &[Value<'_>], kind: ErrorKind) {
    assert_eq!(
        parse_row(fields).unwrap_err(),
        Error {
            row: Some(0),
            kind
        }
    );
}

fn named(bytes: &[u8]) -> Value<'_> {
    Value::String {
        bytes,
        namepath: true,
    }
}

#[test]
fn direct_routes_preserve_zero_based_pins_and_full_gsi_without_inferred_flags() {
    for (number, pin) in [(0, Pin::IntA), (1, Pin::IntB), (2, Pin::IntC), (3, Pin::IntD)] {
        for gsi in [0, 35, u64::from(u32::MAX)] {
            let table = parse_row(&fields(31, number, Value::Integer(0), gsi)).unwrap();
            assert_eq!(table.scope().as_bytes(), SCOPE);
            assert_eq!(
                table.iter().next(),
                Some(&Route {
                    device: 31,
                    pin,
                    source: Source::Direct {
                        gsi: gsi as u32
                    }
                })
            );
        }
    }
}

#[test]
fn address_function_width_pin_and_index_are_checked_before_narrowing() {
    for address in [0, 1, 0xfffe, 0x20ffff, 0x10000ffff, u64::MAX] {
        let mut row = fields(0, 0, Value::Integer(0), 35);
        row[0] = Value::Integer(address);
        reject(&row, ErrorKind::Address);
    }
    for pin in [4, 256, u64::MAX] {
        reject(&fields(0, pin, Value::Integer(0), 35), ErrorKind::Pin);
    }
    for index in [1u64 << 32, u64::MAX] {
        for source in [Value::Integer(0), named(b"LNKA\0")] {
            reject(&fields(0, 0, source, index), ErrorKind::SourceIndex);
        }
    }
}

#[test]
fn exact_root_row_and_field_types_are_required_without_coercions() {
    for value in [Value::Integer(0), Value::Buffer(&[]), named(b"LNKA\0"), Value::Unsupported] {
        assert_eq!(
            parse(&value, SCOPE).unwrap_err(),
            Error {
                row: None,
                kind: ErrorKind::PackageShape
            }
        );
        assert_eq!(
            parse(&Value::Package(&[value]), SCOPE).unwrap_err(),
            Error {
                row: Some(0),
                kind: ErrorKind::PackageShape
            }
        );
    }
    let row = fields(0, 0, Value::Integer(0), 35);
    for length in 0..4 {
        reject(&row[..length], ErrorKind::PackageShape);
    }
    let mut long = row.to_vec();
    long.push(Value::Integer(0));
    reject(&long, ErrorKind::PackageShape);
    for field in [0, 1, 3] {
        for bad in [Value::Buffer(&[0]), Value::Package(&[]), named(b"LNKA\0"), Value::Unsupported]
        {
            let mut bad_row = row;
            bad_row[field] = bad;
            reject(&bad_row, ErrorKind::FieldType);
        }
    }
    assert!(parse(&Value::Package(&[]), SCOPE).unwrap().is_empty());
}

#[test]
fn nonzero_integer_and_literal_sources_reject_complete_table() {
    for source in [
        Value::Integer(1),
        Value::Integer(u64::MAX),
        Value::String {
            bytes: b"LNKA\0",
            namepath: false,
        },
        Value::String {
            bytes: b"\0",
            namepath: false,
        },
        Value::Buffer(b"LNKA\0"),
        Value::Unsupported,
        Value::Package(&[]),
    ] {
        reject(&fields(0, 0, source, 0), ErrorKind::Source);
    }
}

#[test]
fn canonical_name_paths_keep_prefixes_and_scope_without_resolving_them() {
    for (text, prefix) in [
        (
            &b"LNKA\0"[..],
            Prefix::Relative {
                parents: 0,
            },
        ),
        (
            &b"^LNKA\0"[..],
            Prefix::Relative {
                parents: 1,
            },
        ),
        (
            &b"^^AB_1.LNKA\0"[..],
            Prefix::Relative {
                parents: 2,
            },
        ),
        (&b"\\_SB_.LNKA\0"[..], Prefix::Absolute),
    ] {
        let table = parse_row(&fields(2, 1, named(text), 3)).unwrap();
        let Source::Link {
            path,
            descriptor_index,
        } = table.iter().next().unwrap().source
        else {
            panic!()
        };
        assert_eq!(path.as_bytes(), text);
        assert_eq!(path.prefix(), prefix);
        assert_eq!(descriptor_index, 3);
    }
    assert!(parse(&Value::Package(&[]), b"\\\0").is_ok());
    for scope in [&b"_SB_.PCI0\0"[..], b"^PCI0\0"] {
        assert_eq!(parse(&Value::Package(&[]), scope).unwrap_err().kind, ErrorKind::Scope);
    }
    reject(&fields(0, 0, named(b"^^^LNKA\0"), 0), ErrorKind::Scope);
}

#[test]
fn malformed_short_embedded_nul_and_raw_aml_name_encodings_are_rejected() {
    for text in [
        &b""[..],
        b"\0",
        b"LNKA",
        b"LNKA\0\0",
        b"LN\0A\0",
        b"\\\0",
        b"^\0",
        b"_SB.PCI0\0",
        b"LNK_1\0",
        b"LNKA.\0",
        b".LNKA\0",
        b"LNKA..LNKB\0",
        b"lnka\0",
        b"0NKA\0",
        b"LN-A\0",
        b"LN\xffA\0",
        b"\\^LNKA\0",
        b"^\\LNKA\0",
        b"\\\\LNKA\0",
        b"\x2f\x02_SBLNKA\0",
        b"LNKA/LNKB\0",
    ] {
        reject(&fields(0, 0, named(text), 0), ErrorKind::NamePath);
    }
    let good = b"\\_SB_.LNKA\0";
    for length in 0..good.len() {
        assert!(parse_row(&fields(0, 0, named(&good[..length]), 0)).is_err());
    }
}

#[test]
fn name_and_parent_depth_capacities_reject_before_copy() {
    reject(&fields(0, 0, named(&[b'A'; MAX_NAME_BYTES + 1]), 0), ErrorKind::Capacity);
    let mut too_many = vec![b'^'; MAX_PARENT_PREFIXES + 1];
    too_many.extend(b"LNKA\0");
    reject(&fields(0, 0, named(&too_many), 0), ErrorKind::Capacity);
    let scope = b"\\AAAA.BBBB.CCCC.DDDD.EEEE.FFFF.GGGG.HHHH\0";
    let fields = fields(0, 0, named(b"^^^^^^^^LNKA\0"), 0);
    assert!(parse(&Value::Package(&[Value::Package(&fields)]), scope).is_ok());
}

#[test]
fn repeated_device_pin_rejects_even_identical_and_late_entries() {
    let row = fields(0, 0, Value::Integer(0), 35);
    for second in [row, fields(0, 0, Value::Integer(0), 36), fields(0, 0, named(b"LNKA\0"), 0)] {
        assert_eq!(
            parse(&Value::Package(&[Value::Package(&row), Value::Package(&second)]), SCOPE)
                .unwrap_err(),
            Error {
                row: Some(1),
                kind: ErrorKind::Duplicate
            }
        );
    }
    let another_pin = fields(0, 1, Value::Integer(0), 35);
    let another_device = fields(1, 0, Value::Integer(0), 35);
    assert_eq!(
        parse(
            &Value::Package(&[
                Value::Package(&row),
                Value::Package(&another_pin),
                Value::Package(&another_device)
            ]),
            SCOPE
        )
        .unwrap()
        .len(),
        3
    );
}

#[test]
fn late_failure_never_publishes_a_valid_prefix() {
    let first = fields(0, 0, Value::Integer(0), 35);
    let bad = fields(1, 0, Value::Integer(1), 0);
    assert_eq!(
        parse(&Value::Package(&[Value::Package(&first), Value::Package(&bad)]), SCOPE).unwrap_err(),
        Error {
            row: Some(1),
            kind: ErrorKind::Source
        }
    );
}

#[test]
fn aggregate_names_and_route_count_have_separate_bounds() {
    let scope = b"\\_SB_.PCI0.BRG0\0";
    let path = b"^^AAAA.BBBB.CCCC.DDDD.EEEE.FFFF\0";
    assert_eq!(path.len() * MAX_ROUTES, MAX_TOTAL_NAME_BYTES);
    let mut fields: Vec<_> = (0..MAX_ROUTES)
        .map(|i| self::fields((i / 4) as u64, (i % 4) as u64, named(path), 0))
        .collect();
    let rows: Vec<_> = fields.iter().map(|r| Value::Package(r)).collect();
    assert_eq!(parse(&Value::Package(&rows), scope).unwrap().len(), MAX_ROUTES);
    fields[MAX_ROUTES - 1][2] = named(b"^^^AAAA.BBBB.CCCC.DDDD.EEEE.FFFF\0");
    let rows: Vec<_> = fields.iter().map(|r| Value::Package(r)).collect();
    assert_eq!(
        parse(&Value::Package(&rows), scope).unwrap_err(),
        Error {
            row: Some(MAX_ROUTES - 1),
            kind: ErrorKind::Capacity
        }
    );
    let too_many = [Value::Unsupported; MAX_ROUTES + 1];
    assert_eq!(
        parse(&Value::Package(&too_many), SCOPE).unwrap_err(),
        Error {
            row: None,
            kind: ErrorKind::Capacity
        }
    );
}

#[test]
fn returned_names_and_scope_do_not_borrow_the_input_snapshot() {
    let mut scope = SCOPE.to_vec();
    let mut path = b"LNKA\0".to_vec();
    let table =
        parse(&Value::Package(&[Value::Package(&fields(0, 0, named(&path), 2))]), &scope).unwrap();
    scope.fill(0);
    path.fill(0);
    assert_eq!(table.scope().as_bytes(), SCOPE);
    let Source::Link {
        path,
        descriptor_index: 2,
    } = table.iter().next().unwrap().source
    else {
        panic!()
    };
    assert_eq!(path.as_bytes(), b"LNKA\0");
}

#[test]
fn link_index_selects_the_exact_descriptor_and_retains_isa_identity() {
    // Memory32 descriptor first, then small ISA IRQ9, then Extended IRQ35.
    let bytes = [
        0x86, 9, 0, 1, 0, 0x10, 0, 0, 0, 1, 0, 0, 0x23, 0, 2, 0x38, 0x89, 6, 0, 0x1f, 1, 35, 0, 0,
        0, 0x79, 0,
    ];
    let resources = resources::parse(&bytes).unwrap();
    let select = |index| {
        let table = parse_row(&fields(0, 0, named(b"LNKA\0"), index)).unwrap();
        table.iter().next().unwrap().source.select_link_descriptor(&resources)
    };
    assert_eq!(select(0), Err(SelectionError::NotInterrupt));
    assert_eq!(
        select(1),
        Ok(Interrupt {
            number: InterruptNumber::Isa(9),
            trigger: Trigger::Level,
            polarity: Polarity::Low,
            shared: true,
            wake_capable: true
        })
    );
    assert_eq!(
        select(2),
        Ok(Interrupt {
            number: InterruptNumber::Global(35),
            trigger: Trigger::Edge,
            polarity: Polarity::Low,
            shared: true,
            wake_capable: true
        })
    );
    for index in [3, u64::from(u32::MAX)] {
        assert_eq!(select(index), Err(SelectionError::MissingDescriptor));
    }
    assert_eq!(
        Source::Direct {
            gsi: 35
        }
        .select_link_descriptor(&resources),
        Err(SelectionError::NotLink)
    );
}
