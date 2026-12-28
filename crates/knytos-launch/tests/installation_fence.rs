use std::{
    cell::{
        Cell,
        RefCell,
    },
    collections::VecDeque,
    rc::Rc,
};

use knytos_launch::{
    sha256,
    trust::installation::{
        Error,
        nv::{
            NvAccess,
            NvStore,
            SLOT_LEN,
        },
        tpm2::{
            SubmitCommand,
            fence::{
                FencedNv,
                PendingFence,
            },
        },
    },
};
const INDICES: [u32; 3] = [0x1500040, 0x1500041, 0x1500042];
const ATTRS: [u32; 3] = [0x22044014, 0x22045004, 0x22045004];
const AUTH: [u8; 32] = [55; 32];
struct Peer {
    frames: VecDeque<Result<Vec<u8>, Error>>,
    calls: Rc<RefCell<Vec<Vec<u8>>>>,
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
fn make_peer(frames: Vec<Result<Vec<u8>, Error>>) -> Peer {
    Peer {
        frames: frames.into(),
        calls: Rc::new(RefCell::new(Vec::new())),
        drops: Rc::new(Cell::new(0)),
    }
}
fn reply(tag: u16, body: &[u8]) -> Vec<u8> {
    let mut r = tag.to_be_bytes().to_vec();
    r.extend_from_slice(&((10 + body.len()) as u32).to_be_bytes());
    r.extend_from_slice(&0u32.to_be_bytes());
    r.extend_from_slice(body);
    r
}
fn public(position: usize, locked: bool) -> Vec<u8> {
    let mut p = INDICES[position].to_be_bytes().to_vec();
    p.extend_from_slice(&0xbu16.to_be_bytes());
    p.extend_from_slice(
        &(ATTRS[position]
            | if locked {
                0x800
            } else {
                0
            })
        .to_be_bytes(),
    );
    p.extend_from_slice(&[0, 0]);
    p.extend_from_slice(
        &(if position == 0 {
            8
        } else {
            SLOT_LEN as u16
        })
        .to_be_bytes(),
    );
    let mut b = (p.len() as u16).to_be_bytes().to_vec();
    b.extend_from_slice(&p);
    b.extend_from_slice(&34u16.to_be_bytes());
    b.extend_from_slice(&0xbu16.to_be_bytes());
    b.extend_from_slice(&sha256::digest(&p));
    reply(0x8001, &b)
}
fn good() -> Vec<Result<Vec<u8>, Error>> {
    (0..3)
        .map(|p| Ok(public(p, false)))
        .chain((0..3).map(|_| Ok(reply(0x8002, &[0, 0, 0, 0, 0, 0, 1, 0, 0]))))
        .chain((0..3).map(|p| Ok(public(p, true))))
        .collect()
}
fn acquired(peer: Peer) -> FencedNv<'static, Peer> {
    PendingFence::new(peer, INDICES, &AUTH).unwrap().acquire().ok().unwrap()
}
fn data(bytes: &[u8]) -> Vec<u8> {
    let mut b = ((bytes.len() + 2) as u32).to_be_bytes().to_vec();
    b.extend_from_slice(&(bytes.len() as u16).to_be_bytes());
    b.extend_from_slice(bytes);
    b.extend_from_slice(&[0, 0, 1, 0, 0]);
    reply(0x8002, &b)
}
fn pcr() -> Vec<u8> {
    let mut b = 17u32.to_be_bytes().to_vec();
    b.extend_from_slice(&1u32.to_be_bytes());
    b.extend_from_slice(&[0, 11, 3, 0x90, 0, 0]);
    b.extend_from_slice(&2u32.to_be_bytes());
    for value in [4, 7] {
        b.extend_from_slice(&32u16.to_be_bytes());
        b.extend_from_slice(&[value; 32]);
    }
    reply(0x8001, &b)
}
#[test]
fn exact_fence_frames_and_borrowed_installed_reads() {
    let mut frames = good();
    frames.extend((0..3).map(|p| Ok(public(p, true))));
    frames.push(Ok(data(&2u64.to_be_bytes())));
    frames.push(Ok(data(&[7; SLOT_LEN])));
    frames.push(Ok(pcr()));
    let peer = make_peer(frames);
    let calls = peer.calls.clone();
    let drops = peer.drops.clone();
    {
        let mut fence = acquired(peer);
        (&mut fence).qualify().unwrap();
        assert_eq!((&mut fence).counter(), Ok(2));
        assert_eq!((&mut fence).read_slot(1), Ok([7; SLOT_LEN]));
        let snapshot = fence.pcr_snapshot().unwrap();
        assert_eq!(snapshot.update_counter, 17);
        assert_eq!(snapshot.pcr4, [4; 32]);
        assert_eq!(snapshot.pcr7, [7; 32]);
        assert_eq!((&mut fence).increment(), Err(Error::Storage));
        assert_eq!((&mut fence).write_slot(0, &[0; SLOT_LEN]), Err(Error::Storage));
        let requests = calls.borrow();
        assert_eq!(requests.len(), 15);
        for (position, request) in requests[3..6].iter().enumerate() {
            assert_eq!(&request[..10], &[0x80, 2, 0, 0, 0, 63, 0, 0, 1, 0x38]);
            assert_eq!(request.len(), 63);
            assert_eq!(&request[10..14], &INDICES[position].to_be_bytes());
            assert_eq!(&request[14..18], &INDICES[position].to_be_bytes());
            assert_eq!(&request[18..31], &[0, 0, 0, 41, 0x40, 0, 0, 9, 0, 0, 0, 0, 32]);
            assert_eq!(&request[31..], &AUTH);
        }
        assert_eq!(
            &requests[14],
            &[0x80, 1, 0, 0, 0, 20, 0, 0, 1, 0x7e, 0, 0, 0, 1, 0, 11, 3, 0x90, 0, 0]
        );
    }
    assert_eq!(drops.get(), 0);
    assert_eq!(calls.borrow().len(), 15);
}
#[test]
fn every_acquisition_failure_retains_complete_terminal_owner_without_replay() {
    for boundary in 0..9 {
        let mut frames = good();
        frames[boundary] = Err(Error::Storage);
        let peer = make_peer(frames);
        let calls = peer.calls.clone();
        let drops = peer.drops.clone();
        {
            let rejected =
                PendingFence::new(peer, INDICES, &AUTH).unwrap().acquire().err().unwrap();
            assert_eq!(rejected.error(), Error::Storage);
            assert_eq!(
                rejected.attempted_locks(),
                if boundary < 3 {
                    0
                } else {
                    (boundary - 2).min(3) as u8
                }
            );
            assert_eq!(calls.borrow().len(), boundary + 1);
        }
        assert_eq!(drops.get(), 0);
        assert_eq!(calls.borrow().len(), boundary + 1);
    }
    let peer = make_peer(vec![]);
    let drops = peer.drops.clone();
    {
        let _pending = PendingFence::new(peer, INDICES, &AUTH).unwrap();
    }
    assert_eq!(drops.get(), 0);
}
#[test]
fn prelocked_or_wrong_profile_rejects_before_mutation_and_missing_postcondition_retains() {
    let mut frames = good();
    frames[0] = Ok(public(0, true));
    let peer = make_peer(frames);
    let calls = peer.calls.clone();
    let rejected = PendingFence::new(peer, INDICES, &AUTH).unwrap().acquire().err().unwrap();
    assert_eq!(rejected.error(), Error::InvalidNvIndex);
    assert_eq!(rejected.attempted_locks(), 0);
    assert_eq!(calls.borrow().len(), 1);
    for position in 0..3 {
        let mut frames = good();
        frames[6 + position] = Ok(public(position, false));
        let rejected =
            PendingFence::new(make_peer(frames), INDICES, &AUTH).unwrap().acquire().err().unwrap();
        assert_eq!(rejected.attempted_locks(), 3);
        assert_eq!(rejected.error(), Error::InvalidNvIndex);
    }
}
#[test]
fn malformed_lock_replies_stop_after_one_possibly_accepted_lock() {
    let valid = reply(0x8002, &[0, 0, 0, 0, 0, 0, 1, 0, 0]);
    let mut variants = (0..valid.len()).map(|n| valid[..n].to_vec()).collect::<Vec<_>>();
    for offset in [0, 2, 6, 10, 14, 16, 18] {
        let mut bad = valid.clone();
        bad[offset] ^= 0x40;
        variants.push(bad);
    }
    variants.push(vec![0; 1025]);
    for response in variants {
        let mut frames = good();
        frames[3] = Ok(response);
        let peer = make_peer(frames);
        let calls = peer.calls.clone();
        let rejected = PendingFence::new(peer, INDICES, &AUTH).unwrap().acquire().err().unwrap();
        assert_eq!(rejected.attempted_locks(), 1);
        assert_eq!(calls.borrow().len(), 4);
    }
}
#[test]
fn malformed_pcr_and_store_read_failures_block_parent_without_transport_reentry() {
    let valid = pcr();
    let mut variants = (0..valid.len()).map(|n| valid[..n].to_vec()).collect::<Vec<_>>();
    for offset in [0, 2, 6, 14, 18, 20, 21, 24, 28, 62] {
        let mut bad = valid.clone();
        bad[offset] ^= 0x40;
        variants.push(bad);
    }
    let mut extended = valid.clone();
    extended.push(0);
    variants.push(extended);
    variants.push(vec![0; 1025]);
    for response in variants {
        let mut frames = good();
        frames.push(Ok(response));
        let peer = make_peer(frames);
        let calls = peer.calls.clone();
        let mut fence = acquired(peer);
        assert!(fence.pcr_snapshot().is_err());
        assert_eq!(fence.pcr_snapshot(), Err(Error::Blocked));
        assert_eq!((&mut fence).counter(), Err(Error::Blocked));
        assert_eq!(calls.borrow().len(), 10);
    }
    let mut frames = good();
    frames.push(Err(Error::Storage));
    let peer = make_peer(frames);
    let calls = peer.calls.clone();
    let mut fence = acquired(peer);
    assert!(NvStore::installed(&mut fence).is_err());
    assert_eq!(fence.pcr_snapshot(), Err(Error::Blocked));
    assert_eq!(calls.borrow().len(), 10);
}

#[test]
// These inert owners retain through ManuallyDrop without requiring a Drop impl.
#[allow(clippy::drop_non_drop)]
fn adoption_reads_exact_locked_profiles_without_replaying_acquisition() {
    let peer = make_peer((0..3).map(|p| Ok(public(p, true))).collect());
    let calls = peer.calls.clone();
    let drops = peer.drops.clone();
    let fence = PendingFence::new(peer, INDICES, &AUTH).unwrap().adopt_locked().ok().unwrap();
    drop(fence);
    assert_eq!(calls.borrow().len(), 3);
    assert!(calls.borrow().iter().all(|c| c[6..10] == [0, 0, 1, 0x69]));
    assert_eq!(drops.get(), 0);
    for position in 0..3 {
        let mut frames = (0..3).map(|p| Ok(public(p, true))).collect::<Vec<_>>();
        frames[position] = Ok(public(position, false));
        let peer = make_peer(frames);
        let calls = peer.calls.clone();
        let drops = peer.drops.clone();
        let failure =
            PendingFence::new(peer, INDICES, &AUTH).unwrap().adopt_locked().err().unwrap();
        assert_eq!(failure.error(), Error::InvalidNvIndex);
        assert_eq!(failure.attempted_locks(), 0);
        drop(failure);
        assert_eq!(calls.borrow().len(), position + 1);
        assert_eq!(drops.get(), 0);
    }
}
