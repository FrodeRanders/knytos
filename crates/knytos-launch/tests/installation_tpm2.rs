use std::{
    cell::RefCell,
    rc::Rc,
};

use knytos_launch::{
    sha256,
    trust::installation::{
        Error,
        nv::{
            NvAccess,
            SLOT_LEN,
        },
        tpm2::{
            ReadOnlyNv,
            SubmitCommand,
        },
    },
};
const INDICES: [u32; 3] = [0x1500040, 0x1500041, 0x1500042];
struct Peer {
    responses: Vec<Vec<u8>>,
    calls: Rc<RefCell<Vec<Vec<u8>>>>,
}
impl SubmitCommand for Peer {
    fn submit(&mut self, command: &[u8], output: &mut [u8]) -> Result<usize, Error> {
        self.calls.borrow_mut().push(command.to_vec());
        let response = self.responses.remove(0);
        let n = response.len();
        if n > output.len() {
            return Ok(n);
        }
        output[..n].copy_from_slice(&response);
        Ok(n)
    }
}
fn peer(responses: Vec<Vec<u8>>) -> (Peer, Rc<RefCell<Vec<Vec<u8>>>>) {
    let calls = Rc::new(RefCell::new(Vec::new()));
    (
        Peer {
            responses,
            calls: calls.clone(),
        },
        calls,
    )
}
fn reply(tag: u16, body: &[u8]) -> Vec<u8> {
    let mut r = tag.to_be_bytes().to_vec();
    r.extend_from_slice(&((10 + body.len()) as u32).to_be_bytes());
    r.extend_from_slice(&0u32.to_be_bytes());
    r.extend_from_slice(body);
    r
}
fn public(index: u32, size: u16, attrs: u32) -> Vec<u8> {
    let mut p = index.to_be_bytes().to_vec();
    p.extend_from_slice(&0xbu16.to_be_bytes());
    p.extend_from_slice(&attrs.to_be_bytes());
    p.extend_from_slice(&[0, 0]);
    p.extend_from_slice(&size.to_be_bytes());
    let mut b = (p.len() as u16).to_be_bytes().to_vec();
    b.extend_from_slice(&p);
    b.extend_from_slice(&34u16.to_be_bytes());
    b.extend_from_slice(&0xbu16.to_be_bytes());
    b.extend_from_slice(&sha256::digest(&p));
    reply(0x8001, &b)
}
fn data(bytes: &[u8]) -> Vec<u8> {
    let mut b = ((bytes.len() + 2) as u32).to_be_bytes().to_vec();
    b.extend_from_slice(&(bytes.len() as u16).to_be_bytes());
    b.extend_from_slice(bytes);
    b.extend_from_slice(&[0, 0, 1, 0, 0]);
    reply(0x8002, &b)
}
#[test]
fn exact_public_definitions_and_password_read_match_standard_frames() {
    let (transport, calls) = peer(vec![
        public(INDICES[0], 8, 0x22040014),
        public(INDICES[1], SLOT_LEN as u16, 0x22041004),
        public(INDICES[2], SLOT_LEN as u16, 0x22041004),
        data(&41u64.to_be_bytes()),
        data(&[7; SLOT_LEN]),
    ]);
    let key = [55; 32];
    let mut io = ReadOnlyNv::new(transport, INDICES, &key).unwrap();
    io.qualify().unwrap();
    assert_eq!(io.counter(), Ok(41));
    assert_eq!(io.read_slot(1), Ok([7; SLOT_LEN]));
    let calls = calls.borrow();
    assert_eq!(calls.len(), 5);
    assert_eq!(&calls[0], &[0x80, 1, 0, 0, 0, 14, 0, 0, 1, 0x69, 1, 0x50, 0, 0x40]);
    let request = &calls[3];
    assert_eq!(request.len(), 67);
    assert_eq!(&request[..10], &[0x80, 2, 0, 0, 0, 67, 0, 0, 1, 0x4e]);
    assert_eq!(&request[10..18], &[1, 0x50, 0, 0x40, 1, 0x50, 0, 0x40]);
    assert_eq!(&request[18..31], &[0, 0, 0, 41, 0x40, 0, 0, 9, 0, 0, 0, 0, 32]);
    assert_eq!(&request[31..63], &key);
    assert_eq!(&request[63..], &[0, 8, 0, 0]);
}
#[test]
fn malformed_read_responses_never_return_partial_data() {
    let good = data(&41u64.to_be_bytes());
    let mut candidates = Vec::new();
    for n in 0..good.len() {
        candidates.push(good[..n].to_vec());
    }
    for index in [0, 2, 6, 10, 14, 24, 25, 26, 27, 28] {
        let mut bad = good.clone();
        bad[index] ^= 0x40;
        candidates.push(bad);
    }
    let mut extended = good.clone();
    extended.push(0);
    candidates.push(extended);
    candidates.push(vec![0; 1025]);
    for response in candidates {
        let (transport, _) = peer(vec![response]);
        let key = [55; 32];
        let mut io = ReadOnlyNv::new(transport, INDICES, &key).unwrap();
        assert!(io.counter().is_err());
    }
}
#[test]
fn metadata_size_type_identity_and_name_are_required() {
    for response in [
        public(INDICES[0] + 1, 8, 0x22040014),
        public(INDICES[0], 9, 0x22040014),
        public(INDICES[0], 8, 0x22040004),
        public(INDICES[0], 8, 0x22060014),
    ] {
        let (transport, calls) = peer(vec![response]);
        let key = [55; 32];
        let mut io = ReadOnlyNv::new(transport, INDICES, &key).unwrap();
        assert!(io.qualify().is_err());
        assert_eq!(calls.borrow().len(), 1);
    }
    let mut response = public(INDICES[0], 8, 0x22040014);
    *response.last_mut().unwrap() ^= 1;
    let (transport, _) = peer(vec![response]);
    let key = [55; 32];
    assert!(ReadOnlyNv::new(transport, INDICES, &key).unwrap().qualify().is_err());
}
#[test]
fn tpm_errors_are_preserved_and_reads_are_never_replayed() {
    let mut error = reply(0x8001, &[]);
    error[6..10].copy_from_slice(&0x18bu32.to_be_bytes());
    let (transport, calls) = peer(vec![error]);
    let key = [55; 32];
    let mut io = ReadOnlyNv::new(transport, INDICES, &key).unwrap();
    assert_eq!(io.counter(), Err(Error::TpmResponse(0x18b)));
    assert_eq!(calls.borrow().len(), 1);
    assert_eq!(io.write_slot(0, &[0; SLOT_LEN]), Err(Error::Storage));
    assert_eq!(io.increment(), Err(Error::Storage));
    assert_eq!(calls.borrow().len(), 1);
}
#[test]
fn invalid_indices_reject_before_transport() {
    for indices in [[0; 3], [INDICES[0]; 3], [INDICES[0], INDICES[1], 0x02000000]] {
        let (transport, calls) = peer(vec![]);
        let key = [55; 32];
        assert!(ReadOnlyNv::new(transport, indices, &key).is_err());
        assert!(calls.borrow().is_empty());
    }
}
