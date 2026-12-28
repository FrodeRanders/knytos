use std::{
    cell::RefCell,
    rc::Rc,
};

use knytos_launch::trust::installation::{
    Error,
    tpm2::{
        SubmitCommand,
        fifo::{
            Fifo,
            FifoError,
            Phase,
        },
        mmio::Registers,
    },
};
const FAMILY: u32 = 1 << 26;
const COMMAND: [u8; 12] = [0x80, 1, 0, 0, 0, 12, 0, 0, 1, 0x44, 0, 0];
struct State {
    access: u8,
    status: u32,
    interface: u32,
    burst: u32,
    sent: Vec<u8>,
    response: Vec<u8>,
    read: usize,
    writes: Vec<(usize, u8)>,
    tick: u64,
    step: u64,
    drops: usize,
    complete: bool,
    early_expect: bool,
    late_expect: bool,
    ack: bool,
    seize_after_go: bool,
    stalled_burst: bool,
    change_on_ack: bool,
}
struct Io(Rc<RefCell<State>>);
impl Drop for Io {
    fn drop(&mut self) {
        self.0.borrow_mut().drops += 1;
    }
}
impl Registers for Io {
    fn read8(&mut self, offset: usize) -> u8 {
        let mut s = self.0.borrow_mut();
        match offset {
            0 => s.access,
            0x24 => {
                assert!(s.status & 0x90 == 0x90, "no read without valid data");
                let v = s.response[s.read];
                s.read += 1;
                if s.read == s.response.len() {
                    s.status = FAMILY | 0x80;
                }
                v
            }
            _ => panic!("unexpected byte read"),
        }
    }

    fn write8(&mut self, offset: usize, value: u8) {
        let mut s = self.0.borrow_mut();
        s.writes.push((offset, value));
        match (offset, value) {
            (0, 2) => s.access = 0xa0,
            (0x18, 0x40) => {
                if s.read != 0 && s.change_on_ack {
                    s.interface |= 1 << 19;
                }
                if s.read != 0 && !s.ack {
                    s.status = FAMILY;
                } else {
                    s.status = FAMILY | 0x40;
                    s.sent.clear();
                    s.read = 0;
                }
            }
            (0x18, 0x20) => {
                assert_eq!(s.sent, COMMAND);
                assert_eq!(s.status & 8, 0);
                s.status = FAMILY
                    | 0x80
                    | if s.complete {
                        0x10
                    } else {
                        0
                    };
                if s.seize_after_go {
                    s.access = 0xb0;
                }
            }
            (0x24, _) => {
                s.sent.push(value);
                s.status = FAMILY
                    | 0x80
                    | if (s.sent.len() < COMMAND.len() && !s.early_expect) || s.late_expect {
                        8
                    } else {
                        0
                    };
            }
            _ => panic!("unexpected control write"),
        }
    }

    fn read32(&mut self, offset: usize) -> u32 {
        let s = self.0.borrow();
        match offset {
            0x14 => 0x3000_0614,
            0x30 => s.interface,
            0xf00 => 0x0001_1014,
            0x18 => {
                s.status
                    | ((if s.stalled_burst {
                        0
                    } else {
                        s.burst
                    }) << 8)
            }
            _ => panic!("unexpected word read"),
        }
    }

    fn write32(&mut self, _: usize, _: u32) {
        panic!("no word writes");
    }

    fn ticks(&mut self) -> u64 {
        let mut s = self.0.borrow_mut();
        let t = s.tick;
        s.tick += s.step;
        t
    }

    fn barrier(&mut self) {}
}
fn io() -> (Io, Rc<RefCell<State>>) {
    let s = Rc::new(RefCell::new(State {
        access: 0x80,
        status: FAMILY,
        interface: 1 << 13,
        burst: 3,
        sent: vec![],
        response: vec![0x80, 1, 0, 0, 0, 14, 0, 0, 0, 0, 1, 2, 3, 4],
        read: 0,
        writes: vec![],
        tick: 1,
        step: 1,
        drops: 0,
        complete: true,
        early_expect: false,
        late_expect: false,
        ack: true,
        seize_after_go: false,
        stalled_burst: false,
        change_on_ack: false,
    }));
    (Io(s.clone()), s)
}
fn claim(io: Io) -> Fifo<Io> {
    // The synthetic peer has just been reset and no other register user exists.
    unsafe { Fifo::claim_quiescent(io, 1000) }.unwrap_or_else(|e| panic!("{:?}", e.error()))
}
#[test]
fn byte_bursts_last_byte_handshake_exact_drain_and_ack_allow_next_command() {
    let (io, state) = io();
    let mut fifo = claim(io);
    for burst in [1, 3, 512] {
        state.borrow_mut().burst = burst;
        let mut output = [0xa5; 32];
        assert_eq!(fifo.submit(&COMMAND, &mut output), Ok(14));
        assert_eq!(&output[..14], &state.borrow().response);
        assert_eq!(&output[14..], &[0xa5; 18]);
        assert_eq!(fifo.phase(), Phase::Idle);
    }
    let controls =
        state.borrow().writes.iter().filter(|(o, _)| *o == 0x18).copied().collect::<Vec<_>>();
    assert_eq!(controls, [(0x18, 0x40), (0x18, 0x20), (0x18, 0x40)].repeat(3));
    {
        let _abandoned = fifo;
    }
    assert_eq!(state.borrow().drops, 0);
}
#[test]
fn wrong_interface_busy_handover_and_lost_locality_reject_without_abort_or_replay() {
    for variant in 0..3 {
        let (io, s) = io();
        {
            let mut s = s.borrow_mut();
            match variant {
                0 => s.interface = 0x11 | (1 << 14),
                1 => s.status = FAMILY | 0x90,
                _ => s.access = 0x94,
            }
        }
        let failure = unsafe { Fifo::claim_quiescent(io, 1000) }.err().unwrap();
        assert!(matches!(failure.error(), FifoError::Profile | FifoError::Busy));
        assert_eq!(failure.phase(), Phase::Claiming);
        {
            let _abandoned = failure;
        }
        assert!(s.borrow().writes.iter().all(|(o, _)| *o == 0));
        assert_eq!(s.borrow().drops, 0);
    }
    let (io, s) = io();
    let mut f = claim(io);
    s.borrow_mut().seize_after_go = true;
    let mut out = [0xa5; 32];
    assert_eq!(f.submit(&COMMAND, &mut out), Err(Error::Storage));
    assert_eq!(f.phase(), Phase::Executing);
    let writes = s.borrow().writes.clone();
    assert!(f.submit(&COMMAND, &mut out).is_err());
    assert_eq!(s.borrow().writes, writes);
    assert_eq!(out, [0xa5; 32]);
}
#[test]
fn premature_and_stuck_expect_never_issue_go_or_cleanup() {
    for late in [false, true] {
        let (io, s) = io();
        let mut f = claim(io);
        {
            let mut s = s.borrow_mut();
            s.early_expect = !late;
            s.late_expect = late;
            s.step = 20;
        }
        let mut out = [0xa5; 32];
        assert!(f.submit(&COMMAND, &mut out).is_err());
        assert!(!s.borrow().writes.contains(&(0x18, 0x20)));
        assert_eq!(s.borrow().writes.iter().filter(|(o, _)| *o == 0x18).count(), 1);
        let writes = s.borrow().writes.clone();
        assert!(f.submit(&COMMAND, &mut out).is_err());
        assert_eq!(s.borrow().writes, writes);
        assert_eq!(out, [0xa5; 32]);
    }
}
#[test]
fn command_timeout_and_burst_stall_keep_one_budget_and_complete_accepted_phase() {
    for stalled_burst in [false, true] {
        let (io, s) = io();
        let mut f = claim(io);
        {
            let mut s = s.borrow_mut();
            s.complete = false;
            s.stalled_burst = stalled_burst;
            s.step = 10;
        }
        let mut out = [0xa5; 32];
        assert_eq!(f.submit(&COMMAND, &mut out), Err(Error::Storage));
        assert_eq!(
            f.phase(),
            if stalled_burst {
                Phase::Preparing
            } else {
                Phase::Executing
            }
        );
        assert_eq!(s.borrow().writes.iter().filter(|(o, v)| *o == 0x18 && *v == 0x40).count(), 1);
        let writes = s.borrow().writes.clone();
        assert!(f.submit(&COMMAND, &mut out).is_err());
        assert_eq!(s.borrow().writes, writes);
        assert_eq!(out, [0xa5; 32]);
    }
}
#[test]
fn response_underflow_overflow_malformed_header_and_failed_ack_never_expose_prefix() {
    for variant in 0..6 {
        let (io, s) = io();
        let mut f = claim(io);
        {
            let mut s = s.borrow_mut();
            match variant {
                0 => {
                    s.response.pop();
                }
                1 => s.response.push(9),
                2 => s.response[0] = 0,
                3 => s.response[2..6].copy_from_slice(&1025u32.to_be_bytes()),
                4 => {
                    s.ack = false;
                    s.step = 10;
                }
                _ => s.change_on_ack = true,
            }
        }
        let mut out = [0xa5; 32];
        assert!(f.submit(&COMMAND, &mut out).is_err());
        if variant >= 4 {
            assert_eq!(f.phase(), Phase::Acknowledging);
        } else {
            assert_eq!(
                s.borrow().writes.iter().filter(|(o, v)| *o == 0x18 && *v == 0x40).count(),
                1
            );
        }
        let writes = s.borrow().writes.clone();
        assert!(f.submit(&COMMAND, &mut out).is_err());
        assert_eq!(s.borrow().writes, writes);
        assert_eq!(out, [0xa5; 32]);
        {
            let _abandoned = f;
        }
        assert_eq!(s.borrow().drops, 0);
    }
}

#[test]
fn ready_may_advertise_valid_expect_before_the_first_byte() {
    let (io, s) = io();
    s.borrow_mut().status = FAMILY | 0xc8;
    let mut f = claim(io);
    let mut out = [0; 32];
    assert_eq!(f.submit(&COMMAND, &mut out), Ok(14));
}
#[test]
fn clock_regression_invalid_command_and_profile_change_block_before_submission() {
    for variant in 0..3 {
        let (io, s) = io();
        let mut f = claim(io);
        let mut c = COMMAND;
        match variant {
            0 => s.borrow_mut().tick = 0,
            1 => c[5] = 11,
            _ => s.borrow_mut().interface |= 1 << 19,
        }
        let mut out = [0xa5; 32];
        assert!(f.submit(&c, &mut out).is_err());
        assert_eq!(s.borrow().writes, vec![(0, 2)]);
        assert_eq!(out, [0xa5; 32]);
    }
}
