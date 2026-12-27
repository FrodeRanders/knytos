use knytos_launch::trust::installation::{
    ENCODED_LEN,
    handoff::{
        self,
        Error,
        Modules,
    },
};
#[test]
fn exact_module_set_preserves_borrows_and_optional_management() {
    let record = [0; ENCODED_LEN];
    let mut files = vec![
        (handoff::RECORD, record.as_slice()),
        (handoff::LOADER, b"loader"),
        (handoff::CONFIGURATION, b"config"),
    ];
    let parsed = Modules::parse(files.clone()).unwrap();
    let inputs = parsed.artifacts(b"kernel").unwrap();
    assert_eq!(inputs.loader, b"loader");
    assert_eq!(inputs.management, None);
    assert!(core::ptr::eq(parsed.record, &record));
    files.push((handoff::MANAGEMENT, b"sealed"));
    assert_eq!(
        Modules::parse(files).unwrap().artifacts(b"kernel").unwrap().management,
        Some(b"sealed".as_slice())
    );
}
#[test]
fn missing_duplicate_unknown_and_wrong_size_modules_reject() {
    let record = [0; ENCODED_LEN];
    let good = [
        (handoff::RECORD, record.as_slice()),
        (handoff::LOADER, b"loader"),
        (handoff::CONFIGURATION, b"config"),
    ];
    for i in 0..3 {
        let mut files = good.to_vec();
        files.remove(i);
        assert!(matches!(Modules::parse(files), Err(Error::MissingModule)));
        let mut files = good.to_vec();
        files.push(good[i]);
        assert!(matches!(Modules::parse(files), Err(Error::DuplicateModule)));
        let mut files = good;
        files[i].1 = b"";
        assert!(matches!(Modules::parse(files), Err(Error::Size)));
    }
    assert!(matches!(
        Modules::parse([("unknown", b"bytes".as_slice())]),
        Err(Error::UnknownModule)
    ));
    let mut short = good;
    short[0].1 = &record[..ENCODED_LEN - 1];
    assert!(matches!(Modules::parse(short), Err(Error::Size)));
    let mut extended = good.to_vec();
    extended.extend([(handoff::MANAGEMENT, b"sealed".as_slice()), ("extra", b"extra".as_slice())]);
    assert!(matches!(Modules::parse(extended), Err(Error::Count)));
    assert!(matches!(Modules::parse(good).unwrap().artifacts(b""), Err(Error::Size)));
}

#[test]
fn per_file_caps_reject_before_session_or_profile_processing() {
    let record = [0; ENCODED_LEN];
    let config = vec![0; 64 * 1024 + 1];
    let loader = vec![0; 8 * 1024 * 1024 + 1];
    let management = vec![0; 128 * 1024 + 1];
    for (name, bytes) in [
        (handoff::CONFIGURATION, config.as_slice()),
        (handoff::LOADER, loader.as_slice()),
        (handoff::MANAGEMENT, management.as_slice()),
    ] {
        assert!(matches!(Modules::parse([(name, bytes)]), Err(Error::Size)));
    }
    let files = [
        (handoff::RECORD, record.as_slice()),
        (handoff::LOADER, b"loader"),
        (handoff::CONFIGURATION, b"config"),
    ];
    let kernel = vec![0; 64 * 1024 * 1024 + 1];
    assert!(matches!(Modules::parse(files).unwrap().artifacts(&kernel), Err(Error::Size)));
}
