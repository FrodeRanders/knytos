//! The concrete command transport is confined to this disposable host fixture.
//! It uses established tpm2-tools, never native kernel TPM parsing or keys.
use std::{
    fs::File,
    io::Write,
    process::{
        Command,
        Stdio,
    },
};

use knytos_launch::trust::{
    installation::{
        BootArtifacts,
        Error,
        OpenMode,
        ProtectedStore,
        Session,
        nv::{
            NvAccess,
            NvStore,
            SLOT_LEN,
            Slot,
        },
    },
    signed_policy,
};
#[path = "support/installation.rs"]
mod fixture;
use fixture::*;

const COUNTER: &str = "0x1500040";
const SLOTS: [&str; 2] = ["0x1500041", "0x1500042"];
const BAD_SLOT: &str = "0x1500043";
const AUTH: &str = "file:/fixture/nv.auth";

struct Tools {
    // All tool owners for this TPM use one runner-provided exclusive lock.
    _fence: File,
    lose_write: bool,
    lose_increment: bool,
}
fn invoke(args: &[&str], input: Option<&[u8]>) -> Result<Vec<u8>, Error> {
    let wrapper = std::env::var_os("KNYTOS_TPM_WRAPPER").ok_or(Error::Storage)?;
    let mut child = Command::new(wrapper)
        .args(args)
        .stdin(
            if input.is_some() {
                Stdio::piped()
            } else {
                Stdio::null()
            },
        )
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|_| Error::Storage)?;
    let write_error = if let Some(bytes) = input {
        child.stdin.take().is_none_or(|mut stdin| stdin.write_all(bytes).is_err())
    } else {
        false
    };
    let output = child.wait_with_output().map_err(|_| Error::Storage)?;
    if write_error || !output.status.success() {
        eprintln!(
            "TPM fixture command {} failed, exit {:?}: {}",
            args[0],
            output.status.code(),
            String::from_utf8_lossy(&output.stderr)
        );
        return Err(Error::Storage);
    }
    Ok(output.stdout)
}
impl Tools {
    fn open() -> Self {
        let file = File::options()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(std::env::var_os("KNYTOS_TPM_LOCK").expect("fixture lock"))
            .unwrap();
        file.lock().unwrap();
        Self {
            _fence: file,
            lose_write: false,
            lose_increment: false,
        }
    }

    fn public(index: &str, expected_size: usize, expected_attributes: u32) -> Result<(), Error> {
        // The pinned tool can return an abnormal exit on a missing direct
        // NV_ReadPublic handle. Establish presence through capability inventory
        // before asking for the public definition, under this owner's fence.
        let handles = invoke(&["tpm2_getcap", "handles-nv-index"], None)?;
        let handles = std::str::from_utf8(&handles).map_err(|_| Error::Storage)?;
        if !handles.lines().any(|line| {
            line.trim().strip_prefix("- ").is_some_and(|handle| handle.eq_ignore_ascii_case(index))
        }) {
            return Err(Error::Storage);
        }
        let bytes = invoke(&["tpm2_nvreadpublic", index], None)?;
        let text = std::str::from_utf8(&bytes).map_err(|_| Error::Storage)?;
        let mut section = "";
        let mut size = None;
        let mut attrs = None;
        let mut hash = None;
        for line in text.lines().map(str::trim) {
            if line == "hash algorithm:" {
                section = "hash";
            } else if line == "attributes:" {
                section = "attrs";
            } else if let Some(value) = line.strip_prefix("value: 0x") {
                let value = u32::from_str_radix(value, 16).map_err(|_| Error::Storage)?;
                match section {
                    "hash" => hash = Some(value),
                    "attrs" => attrs = Some(value),
                    _ => return Err(Error::Storage),
                }
            } else if let Some(value) = line.strip_prefix("size: ") {
                size = Some(value.parse::<usize>().map_err(|_| Error::Storage)?);
            }
        }
        // WRITTEN is expected after provisioning. All other attributes must
        // match, including type, authorization, WRITEALL and persistence.
        if size != Some(expected_size)
            || hash != Some(0xb)
            || attrs.map(|v| v & !0x20000000) != Some(expected_attributes)
        {
            return Err(Error::Storage);
        }
        Ok(())
    }
}
impl NvAccess for Tools {
    fn qualify(&mut self) -> Result<(), Error> {
        Self::public(COUNTER, 8, 0x02040014)?;
        for slot in SLOTS {
            Self::public(slot, SLOT_LEN, 0x02041004)?;
        }
        Ok(())
    }

    fn counter(&mut self) -> Result<u64, Error> {
        let raw = invoke(&["tpm2_nvread", "-P", AUTH, "-s", "8", COUNTER], None)?;
        Ok(u64::from_be_bytes(raw.try_into().map_err(|_| Error::Storage)?))
    }

    fn read_slot(&mut self, slot: usize) -> Result<Slot, Error> {
        invoke(&["tpm2_nvread", "-P", AUTH, "-s", "552", SLOTS[slot]], None)?
            .try_into()
            .map_err(|_| Error::Storage)
    }

    fn write_slot(&mut self, slot: usize, value: &Slot) -> Result<(), Error> {
        invoke(&["tpm2_nvwrite", "-P", AUTH, "-i", "-", SLOTS[slot]], Some(value))?;
        if self.lose_write {
            self.lose_write = false;
            Err(Error::Storage)
        } else {
            Ok(())
        }
    }

    fn increment(&mut self) -> Result<(), Error> {
        invoke(&["tpm2_nvincrement", "-P", AUTH, COUNTER], None)?;
        if self.lose_increment {
            self.lose_increment = false;
            Err(Error::Storage)
        } else {
            Ok(())
        }
    }
}
fn selected(management: &[u8]) -> BootArtifacts<'_> {
    artifacts(Some(management))
}

#[test]
#[ignore = "requires the isolated software TPM runner"]
fn real_nv_installation_recovery_rotation_and_replay_rejection() {
    let key = anchor();
    let original_policy = policy(7, [0; 32]);
    let initial;
    {
        let mut io = Tools::open();
        initial = io.counter().unwrap();
        assert!(Tools::public(BAD_SLOT, SLOT_LEN, 0x02041004).is_err());
        let mut store = NvStore::enrolling(io, initial).unwrap();
        let mut session = Session::open(
            &mut store,
            &key,
            cluster(),
            OpenMode::Enrollment {
                minimum_policy_sequence: 7,
            },
        )
        .unwrap();
        let prepared = session.prepare(&original_policy, &selected(b"resource A")).unwrap();
        session.commit(prepared).unwrap();
        assert!(session.select(&selected(b"resource A")).is_ok());
    }
    // Inject uncertainty after an actual slot write, before counter commit.
    {
        let mut io = Tools::open();
        io.lose_write = true;
        let mut store = NvStore::installed(io).unwrap();
        let mut session = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
        let candidate = session.prepare(&original_policy, &selected(b"resource B")).unwrap();
        assert_eq!(session.commit(candidate), Err(Error::CommitUncertain));
        assert!(matches!(session.select(&selected(b"resource A")), Err(Error::Blocked)));
    }
    {
        let mut store = NvStore::installed(Tools::open()).unwrap();
        let mut session = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
        assert!(session.select(&selected(b"resource A")).is_ok());
        assert!(matches!(session.select(&selected(b"resource B")), Err(Error::ArtifactMismatch)));
    }
    // Inject lost observation after the TPM really increments its counter.
    {
        let mut io = Tools::open();
        io.lose_increment = true;
        let mut store = NvStore::installed(io).unwrap();
        let mut session = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
        let candidate = session.prepare(&original_policy, &selected(b"resource C")).unwrap();
        assert_eq!(session.commit(candidate), Err(Error::CommitUncertain));
    }
    let before_rotation;
    {
        let mut io = Tools::open();
        before_rotation = [io.read_slot(0).unwrap(), io.read_slot(1).unwrap()];
        let mut store = NvStore::installed(io).unwrap();
        let mut session = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
        assert!(session.select(&selected(b"resource C")).is_ok());
        let next = policy(8, signed_policy::signature_digest(&original_policy).unwrap());
        let prepared = session.prepare(&next, &selected(b"resource D")).unwrap();
        session.commit(prepared).unwrap();
        assert!(session.prepare(&original_policy, &selected(b"resource A")).is_err());
    }
    invoke(&["restart-fixture"], None).unwrap();
    {
        let mut store = NvStore::installed(Tools::open()).unwrap();
        let mut session = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
        assert_eq!(
            session.select(&selected(b"resource D")).unwrap().policy().policy().public().sequence,
            8
        );
        assert!(matches!(session.select(&selected(b"resource A")), Err(Error::ArtifactMismatch)));
    }
    {
        let mut io = Tools::open();
        let committed = io.counter().unwrap();
        assert_eq!(committed, initial + 3);
        let good = [io.read_slot(0).unwrap(), io.read_slot(1).unwrap()];
        // Authorized fixture corruption represents restored old media. It
        // deliberately leaves the monotonic counter at its current value.
        for (index, slot) in before_rotation.iter().enumerate() {
            io.write_slot(index, slot).unwrap();
        }
        assert!(NvStore::installed(io).unwrap().read_resolved().is_err());
        let mut io = Tools::open();
        for (index, slot) in good.iter().enumerate() {
            io.write_slot(index, slot).unwrap();
        }
        let mut bad = good[0];
        bad[8 + 12] ^= 1;
        io.write_slot(0, &bad).unwrap();
        assert!(NvStore::installed(io).unwrap().read_resolved().is_err());
        let mut io = Tools::open();
        io.write_slot(0, &good[0]).unwrap();
        assert!(NvStore::installed(io).unwrap().read_resolved().is_ok());
    }
    // Actual TPM authorization checks, with no supplied index authorization.
    assert!(invoke(&["tpm2_nvwrite", "-i", "-", SLOTS[0]], Some(&[0; SLOT_LEN])).is_err());
    assert!(invoke(&["tpm2_nvincrement", COUNTER], None).is_err());
    assert!(invoke(&["tpm2_nvundefine", "-C", "o", SLOTS[1]], None).is_err());
    invoke(&["tpm2_nvundefine", "-C", "o", "-P", "file:/fixture/owner.auth", SLOTS[1]], None)
        .unwrap();
    assert!(NvStore::installed(Tools::open()).is_err());
    println!(
        "TPM installation passed: staged-write recovery, committed-write recovery, rotation, \
         restart, record replay, active corruption, weaker metadata, missing index and \
         unauthorized mutation/deletion rejection"
    );
}
