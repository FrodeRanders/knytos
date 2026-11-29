use knytos_launch::environment::{
    self,
    Entry,
    Environment,
    Error,
};

#[test]
fn complete_byte_environment_round_trip_and_no_partial_encode() {
    let entries = [
        Entry {
            key: b"GREETING",
            value: "native-λ=a".as_bytes(),
        },
        Entry {
            key: b"EMPTY",
            value: b"",
        },
    ];
    let size = environment::encoded_len(&entries).unwrap();
    let mut bytes = vec![0xa5; size];
    let mut too_small = vec![0xa5; size - 1];
    assert_eq!(environment::encode(&entries, &mut too_small), Err(Error::OutputTooSmall));
    assert!(too_small.iter().all(|b| *b == 0xa5));
    environment::encode(&entries, &mut bytes).unwrap();
    let env = Environment::decode(&bytes).unwrap();
    assert_eq!(env.entries().collect::<Vec<_>>(), entries);
    assert_eq!(env.len(), 2);
    for end in 0..bytes.len() {
        assert!(Environment::decode(&bytes[..end]).is_err());
    }
    bytes.push(0);
    assert!(Environment::decode(&bytes).is_err());
}

#[test]
fn invalid_names_duplicates_versions_and_bounds_reject() {
    for key in [b"".as_slice(), b"A=B", b"A\0"] {
        assert_eq!(
            environment::encoded_len(&[Entry {
                key,
                value: b""
            }]),
            Err(Error::Invalid)
        );
    }
    assert_eq!(
        environment::encoded_len(&[Entry {
            key: b"A",
            value: b"v\0"
        }]),
        Err(Error::Invalid)
    );
    assert_eq!(
        environment::encoded_len(&[
            Entry {
                key: b"A",
                value: b"one"
            },
            Entry {
                key: b"A",
                value: b"two"
            }
        ]),
        Err(Error::Duplicate)
    );
    let mut bytes = [0; 12];
    environment::encode(&[], &mut bytes).unwrap();
    assert!(Environment::decode(&bytes).unwrap().is_empty());
    bytes[7] = b'2';
    assert!(Environment::decode(&bytes).is_err());
    let entries = vec![
        Entry {
            key: b"A",
            value: b""
        };
        129
    ];
    assert_eq!(environment::encoded_len(&entries), Err(Error::TooLarge));
    assert_eq!(
        environment::encoded_len(&[Entry {
            key: b"A",
            value: &[b'v'; 1024]
        }]),
        Err(Error::TooLarge)
    );
}

#[test]
fn duplicate_and_invalid_records_reject_on_decode_too() {
    let entries = [
        Entry {
            key: b"A",
            value: b"",
        },
        Entry {
            key: b"B",
            value: b"",
        },
    ];
    let mut bytes = vec![0; environment::encoded_len(&entries).unwrap()];
    environment::encode(&entries, &mut bytes).unwrap();
    bytes[21] = b'A';
    assert_eq!(Environment::decode(&bytes).unwrap_err(), Error::Duplicate);
    bytes[21] = b'=';
    assert_eq!(Environment::decode(&bytes).unwrap_err(), Error::Invalid);
}
