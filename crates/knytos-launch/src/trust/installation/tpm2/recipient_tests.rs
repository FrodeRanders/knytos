extern crate std;
use std::{
    cell::{
        Cell,
        RefCell,
    },
    collections::VecDeque,
    rc::Rc,
};

use ed25519_compact::{
    KeyPair,
    Seed,
};

use super::*;
const AUTH: [u8; 32] = [55; 32];
const INDICES: [u32; 3] = [0x1500040, 0x1500041, 0x1500042];
const SESSION: u32 = 0x03000000;
struct Peer {
    frames: VecDeque<Result<std::vec::Vec<u8>, Error>>,
    calls: Rc<RefCell<std::vec::Vec<std::vec::Vec<u8>>>>,
    drops: Rc<Cell<usize>>,
}
impl Drop for Peer {
    fn drop(&mut self) {
        self.drops.set(self.drops.get() + 1);
    }
}
impl SubmitCommand for Peer {
    fn submit(&mut self, command: &[u8], output: &mut [u8]) -> Result<usize, Error> {
        self.calls.borrow_mut().push(command.to_vec());
        let frame = self.frames.pop_front().expect("no unexpected command")?;
        if frame.len() <= output.len() {
            output[..frame.len()].copy_from_slice(&frame);
        }
        Ok(frame.len())
    }
}
fn peer(frames: std::vec::Vec<Result<std::vec::Vec<u8>, Error>>) -> Peer {
    Peer {
        frames: frames.into(),
        calls: Rc::new(RefCell::new(std::vec::Vec::new())),
        drops: Rc::new(Cell::new(0)),
    }
}
fn response(tag: u16, body: &[u8]) -> std::vec::Vec<u8> {
    let mut r = tag.to_be_bytes().to_vec();
    r.extend_from_slice(&((10 + body.len()) as u32).to_be_bytes());
    r.extend_from_slice(&0u32.to_be_bytes());
    r.extend_from_slice(body);
    r
}
fn blob(bytes: &[u8]) -> std::vec::Vec<u8> {
    let mut r = (bytes.len() as u16).to_be_bytes().to_vec();
    r.extend_from_slice(bytes);
    r
}
fn public(policy: &[u8; 32]) -> (std::vec::Vec<u8>, [u8; 34]) {
    let mut p = std::vec![0, 8, 0, 11, 0, 0, 0, 0x12];
    p.extend(blob(policy));
    p.extend_from_slice(&[0, 0x10]);
    p.extend(blob(&[8; 32]));
    let mut name = [0; 34];
    name[..2].copy_from_slice(&SHA256.to_be_bytes());
    name[2..].copy_from_slice(&sha256::digest(&p));
    let mut body = blob(&p);
    body.extend(blob(&name));
    body.extend(blob(&name));
    (response(NO_SESSIONS, &body), name)
}
fn signed(snapshot: &InstalledSnapshot, policy: [u8; 32], name: [u8; 34]) -> ([u8; 256], [u8; 32]) {
    let pair = KeyPair::from_seed(Seed::new([31; 32]));
    let mut bytes =
        encode_unsigned(&snapshot.record, snapshot.counter, &[7; 64], &policy, &name).unwrap();
    let sig = pair.sk.sign(signature_digest(&bytes).unwrap(), None);
    bytes[192..].copy_from_slice(sig.as_ref());
    (bytes, *pair.pk)
}
fn setup()
-> (std::vec::Vec<Result<std::vec::Vec<u8>, Error>>, InstalledSnapshot, VerifiedEnrollment) {
    let snapshot = InstalledSnapshot {
        counter: 2,
        slot: 0,
        record: [1; 512],
    };
    let policy = [9; 32];
    let (public, name) = public(&policy);
    let (bytes, root) = signed(&snapshot, policy, name);
    let enrollment =
        verify_enrollment(&bytes, &root, installation::record_digest(&snapshot.record), 2).unwrap();
    let empty_pw = response(SESSIONS, &[0, 0, 0, 0, 0, 0, 1, 0, 0]);
    let empty = response(NO_SESSIONS, &[]);
    let mut session = SESSION.to_be_bytes().to_vec();
    session.extend(blob(&[5; 32]));
    let mut frames = std::vec![
        Ok(public),
        Ok(response(NO_SESSIONS, &blob(&[6; 32]))),
        Ok(response(NO_SESSIONS, &session)),
        Ok(empty.clone())
    ];
    frames.extend((0..17).map(|_| Ok(empty_pw.clone())));
    frames.push(Ok(empty.clone()));
    let secret = blob(&[77; 32]);
    let mut body = (secret.len() as u32).to_be_bytes().to_vec();
    body.extend(secret);
    body.extend(blob(&[6; 32]));
    body.push(1);
    body.extend_from_slice(&[0, 0]);
    frames.push(Ok(response(SESSIONS, &body)));
    frames.push(Ok(empty));
    (frames, snapshot, enrollment)
}
fn fence(peer: Peer) -> FencedNv<'static, Peer> {
    FencedNv {
        reader: ManuallyDrop::new(ReadOnlyNv::new(peer, INDICES, &AUTH).unwrap()),
        blocked: false,
        release_started: false,
    }
}
#[test]
fn enrollment_requires_exact_signature_context_state_and_grammar() {
    let snapshot = InstalledSnapshot {
        counter: 2,
        slot: 0,
        record: [1; 512],
    };
    let (_, name) = public(&[9; 32]);
    let (bytes, root) = signed(&snapshot, [9; 32], name);
    let digest = installation::record_digest(&snapshot.record);
    assert!(verify_enrollment(&bytes, &root, digest, 2).is_ok());
    for size in 0..256 {
        assert!(verify_enrollment(&bytes[..size], &root, digest, 2).is_err());
    }
    for offset in [0, 8, 40, 48, 112, 144, 178, 192, 255] {
        let mut bad = bytes;
        bad[offset] ^= 1;
        assert!(verify_enrollment(&bad, &root, digest, 2).is_err());
    }
    assert!(verify_enrollment(&bytes, &root, digest, 3).is_err());
    assert!(verify_enrollment(&bytes, &root, [2; 32], 2).is_err());
    assert!(verify_enrollment(&bytes, &[0; 32], digest, 2).is_err());
    let mut extended = bytes.to_vec();
    extended.push(0);
    assert!(verify_enrollment(&extended, &root, digest, 2).is_err());
}
#[test]
fn complete_policy_frames_cover_counter_entire_record_and_confirmed_flush() {
    let (frames, snapshot, enrollment) = setup();
    let peer = peer(frames);
    let calls = peer.calls.clone();
    let drops = peer.drops.clone();
    let mut fence = fence(peer);
    {
        let released = fence.release_recipient(&enrollment, &snapshot).ok().unwrap();
        assert_eq!(*released.key, [77; 32]);
    }
    let calls = calls.borrow();
    assert_eq!(calls.len(), 24);
    assert_eq!(&calls[2][10..18], &[0x40, 0, 0, 7, 0x40, 0, 0, 7]);
    assert_eq!(&calls[2][54..], &[1, 0, 0x10, 0, 11]);
    let mut covered = std::vec::Vec::new();
    for (number, command) in calls[5..21].iter().enumerate() {
        assert_eq!(command.len(), 105);
        assert_eq!(&command[10..14], &INDICES[1].to_be_bytes());
        assert_eq!(&command[18..22], &SESSION.to_be_bytes());
        assert_eq!(&command[35..67], &AUTH);
        assert_eq!(&command[67..69], &[0, 32]);
        assert_eq!(&command[101..103], &(8 + 32 * number as u16).to_be_bytes());
        assert_eq!(&command[103..], &[0, 0]);
        covered.extend_from_slice(&command[69..101]);
    }
    assert_eq!(covered, snapshot.record);
    assert_eq!(&calls[4][69..77], &2u64.to_be_bytes());
    assert_eq!(&calls[22][18..22], &SESSION.to_be_bytes());
    assert_eq!(calls[22][24], 1);
    assert_eq!(&calls[23], &[0x80, 1, 0, 0, 0, 14, 0, 0, 1, 0x65, 3, 0, 0, 0]);
    assert_eq!(drops.get(), 0);
}
#[test]
fn every_command_failure_retains_phase_blocks_reentry_and_erases_key() {
    for point in 0..24 {
        let (mut frames, snapshot, enrollment) = setup();
        frames[point] = Err(Error::Storage);
        let peer = peer(frames);
        let calls = peer.calls.clone();
        let drops = peer.drops.clone();
        let mut fence = fence(peer);
        {
            let failure = fence.release_recipient(&enrollment, &snapshot).err().unwrap();
            assert_eq!(failure.error(), ReleaseError::State(Error::Storage));
            assert_eq!(*failure._owner.key, [0; 32]);
            if point == 2 {
                assert!(matches!(failure._owner.phase, Phase::StartSubmitted));
            }
            if point == 23 {
                assert!(matches!(failure._owner.phase, Phase::Flushing(_)));
            }
        }
        assert_eq!(calls.borrow().len(), point + 1);
        assert_eq!(fence.pcr_snapshot(), Err(Error::Blocked));
        {
            let _failure = fence.release_recipient(&enrollment, &snapshot).err().unwrap();
        }
        assert_eq!(calls.borrow().len(), point + 1);
        assert_eq!(drops.get(), 0);
    }
}
#[test]
fn malformed_session_secret_and_flush_frames_never_expose_partial_key() {
    let (valid, _, _) = setup();
    for point in [0, 1, 2, 22, 23] {
        let original = valid[point].as_ref().unwrap();
        let mut variants =
            (0..original.len()).map(|n| original[..n].to_vec()).collect::<std::vec::Vec<_>>();
        let mut extended = original.clone();
        extended.push(0);
        variants.push(extended);
        variants.push(std::vec![0;1025]);
        for reply in variants {
            let (mut frames, snapshot, enrollment) = setup();
            frames[point] = Ok(reply);
            let peer = peer(frames);
            let calls = peer.calls.clone();
            let mut fence = fence(peer);
            {
                let failure = fence.release_recipient(&enrollment, &snapshot).err().unwrap();
                assert_eq!(*failure._owner.key, [0; 32]);
            }
            assert_eq!(calls.borrow().len(), point + 1);
            assert_eq!(fence.pcr_snapshot(), Err(Error::Blocked));
        }
    }
}
#[test]
fn object_policy_and_session_identity_reject_substitution() {
    let (valid, _, _) = setup();
    for (point, offset) in
        [(0, 18), (0, 22), (0, 30), (0, 75), (1, 10), (2, 10), (2, 14), (22, 15), (22, 82)]
    {
        let (mut frames, snapshot, enrollment) = setup();
        let mut response = valid[point].as_ref().unwrap().clone();
        response[offset] ^= 1;
        frames[point] = Ok(response);
        let peer = peer(frames);
        let calls = peer.calls.clone();
        let mut fence = fence(peer);
        {
            let failure = fence.release_recipient(&enrollment, &snapshot).err().unwrap();
            assert_eq!(*failure._owner.key, [0; 32]);
        }
        assert_eq!(calls.borrow().len(), point + 1);
    }
}
#[test]
fn completed_release_is_one_shot_and_wrong_recipient_is_not_used() {
    let (frames, snapshot, enrollment) = setup();
    let peer = peer(frames);
    let calls = peer.calls.clone();
    let mut fence = fence(peer);
    {
        let released = fence.release_recipient(&enrollment, &snapshot).ok().unwrap();
        let trust = AdmissionTrust {
            sequence: 7,
            cluster_id: [1; 32],
            artifact_key: [2; 32],
            deployment_key: [3; 32],
            operations_key: [4; 32],
            recipient_key: operations::recipient_public_key(&[78; 32]).unwrap(),
        };
        assert!(matches!(released.open_management(&[], &trust), Err(ReleaseError::Recipient)));
    }
    {
        let failure = fence.release_recipient(&enrollment, &snapshot).err().unwrap();
        assert_eq!(failure.error(), ReleaseError::State(Error::Blocked));
    }
    assert_eq!(calls.borrow().len(), 24);
}
