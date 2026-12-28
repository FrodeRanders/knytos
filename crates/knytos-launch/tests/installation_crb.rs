use std::{
    cell::RefCell,
    rc::Rc,
};

use knytos_launch::trust::installation::{
    Error,
    tpm2::{
        SubmitCommand,
        crb::{
            Crb,
            CrbError,
            acpi_crb_base,
        },
        mmio::{
            PAGE_BYTES,
            Registers,
        },
    },
};

const BASE: u64 = 0xfed4_0000;
const COMMAND: [u8; 10] = [0x80, 1, 0, 0, 0, 10, 0, 0, 1, 0x7b];

struct State {
    page: [u8; PAGE_BYTES],
    writes: Vec<(usize, u32)>,
    commands: Vec<Vec<u8>>,
    response: Vec<u8>,
    complete: bool,
    move_buffer: bool,
    tick: u64,
    step: u64,
    drops: usize,
}
impl State {
    fn put32(&mut self, offset: usize, value: u32) {
        self.page[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
    }

    fn get32(&self, offset: usize) -> u32 {
        u32::from_le_bytes(self.page[offset..offset + 4].try_into().unwrap())
    }
}
struct Io(Rc<RefCell<State>>);
impl Drop for Io {
    fn drop(&mut self) {
        self.0.borrow_mut().drops += 1;
    }
}
impl Registers for Io {
    fn read8(&mut self, offset: usize) -> u8 {
        self.0.borrow().page[offset]
    }

    fn write8(&mut self, offset: usize, value: u8) {
        let mut s = self.0.borrow_mut();
        s.page[offset] = value;
        s.writes.push((offset, u32::from(value)));
    }

    fn read32(&mut self, offset: usize) -> u32 {
        let mut s = self.0.borrow_mut();
        if offset == 0x4c && s.get32(offset) == 1 && s.complete {
            let response = s.response.clone();
            s.page[0x80..0x80 + response.len()].copy_from_slice(&response);
            s.put32(0x4c, 0);
            if s.move_buffer {
                s.put32(0x68, BASE as u32 + 0x1000);
            }
        }
        s.get32(offset)
    }

    fn write32(&mut self, offset: usize, value: u32) {
        let mut s = self.0.borrow_mut();
        s.writes.push((offset, value));
        s.put32(offset, value);
        match offset {
            0x08 => {
                assert_eq!(value, 1);
                s.put32(0, 0x82);
                s.put32(0x0c, 1);
            }
            0x40 => {
                assert_eq!(value, 1);
                s.put32(0x40, 0);
                s.put32(0x44, 0);
            }
            0x4c => {
                assert_eq!(value, 1);
                let n = u32::from_be_bytes(s.page[0x82..0x86].try_into().unwrap()) as usize;
                let command = s.page[0x80..0x80 + n].to_vec();
                s.commands.push(command);
            }
            _ => panic!("unexpected control write"),
        }
    }

    fn ticks(&mut self) -> u64 {
        let mut s = self.0.borrow_mut();
        let now = s.tick;
        s.tick += s.step;
        now
    }

    fn barrier(&mut self) {}
}
fn io() -> (Io, Rc<RefCell<State>>) {
    let mut s = State {
        page: [0; PAGE_BYTES],
        writes: vec![],
        commands: vec![],
        response: vec![0x80, 1, 0, 0, 0, 14, 0, 0, 0, 0, 1, 2, 3, 4],
        complete: true,
        move_buffer: false,
        tick: 1,
        step: 1,
        drops: 0,
    };
    s.put32(0, 0x80);
    s.put32(0x30, 0x11 | (1 << 14) | (1 << 17));
    s.put32(0x58, (PAGE_BYTES - 0x80) as u32);
    s.put32(0x5c, BASE as u32 + 0x80);
    s.put32(0x64, (PAGE_BYTES - 0x80) as u32);
    s.put32(0x68, BASE as u32 + 0x80);
    let state = Rc::new(RefCell::new(s));
    (Io(state.clone()), state)
}
fn claim(io: Io) -> Crb<Io> {
    Crb::claim(io, BASE, 100).unwrap_or_else(|e| panic!("{:?}", e.error()))
}
fn checksum(table: &mut [u8]) {
    table[9] = 0;
    table[9] = 0u8.wrapping_sub(table.iter().fold(0u8, |a, b| a.wrapping_add(*b)));
}
fn table() -> Vec<u8> {
    let mut t = vec![0; 76];
    t[..4].copy_from_slice(b"TPM2");
    t[4..8].copy_from_slice(&76u32.to_le_bytes());
    t[8] = 4;
    t[40..48].copy_from_slice(&(BASE + 0x40).to_le_bytes());
    t[48..52].copy_from_slice(&7u32.to_le_bytes());
    checksum(&mut t);
    t
}
#[test]
fn descriptor_bounds_checksum_method_and_entire_physical_page_are_required() {
    let t = table();
    assert_eq!(acpi_crb_base(&t, 0xffff_ffff), Ok(BASE));
    for n in 0..t.len() {
        assert_eq!(acpi_crb_base(&t[..n], u64::MAX), Err(CrbError::Profile));
    }
    let mut longer = t.clone();
    longer.push(0);
    assert_eq!(acpi_crb_base(&longer, u64::MAX), Err(CrbError::Profile));
    for offset in [0, 4, 8, 9, 36, 38, 40, 48, 52] {
        let mut bad = t.clone();
        bad[offset] ^= 1;
        if offset != 9 {
            checksum(&mut bad);
        }
        assert_eq!(acpi_crb_base(&bad, u64::MAX), Err(CrbError::Profile));
    }
    assert_eq!(acpi_crb_base(&t, BASE + 0xffe), Err(CrbError::Profile));
    assert_eq!(acpi_crb_base(&t, BASE + 0xfff), Ok(BASE));
}
#[test]
// Exercise abandonment of owners whose inert retention uses ManuallyDrop fields.
#[allow(clippy::drop_non_drop)]
fn completed_commands_copy_only_after_erasure_and_drop_keeps_locality_and_mapping() {
    let (io, state) = io();
    let mut engine = claim(io);
    for _ in 0..2 {
        let mut out = [0xa5; 32];
        assert_eq!(engine.submit(&COMMAND, &mut out), Ok(14));
        let s = state.borrow();
        assert_eq!(&out[..14], &s.response);
        assert_eq!(&out[14..], &[0xa5; 18]);
        assert_eq!(&s.page[0x80..0x80 + 14], &[0; 14]);
    }
    drop(engine);
    let s = state.borrow();
    assert_eq!(s.commands, vec![COMMAND.to_vec(); 2]);
    assert_eq!(s.drops, 0);
    let controls = s.writes.iter().filter(|(o, _)| *o < 0x80).copied().collect::<Vec<_>>();
    assert_eq!(controls, vec![(8, 1), (0x40, 1), (0x4c, 1), (0x40, 1), (0x4c, 1)]);
}
#[test]
#[allow(clippy::drop_non_drop)]
fn invalid_register_profiles_reject_without_control_writes_or_owner_destruction() {
    for (offset, value) in [
        (0x30, 0),
        (0, 0x86),
        (0x58, 1023),
        (0x5c, BASE as u32),
        (0x60, 1),
        (0x64, 4096),
        (0x68, BASE as u32 + 0x1000),
        (0x4c, 1),
        (0x40, 1),
    ] {
        let (io, state) = io();
        {
            let mut s = state.borrow_mut();
            s.complete = false;
            s.put32(offset, value);
        }
        let failure = Crb::claim(io, BASE, 100).err().unwrap();
        assert!(matches!(failure.error(), CrbError::Profile | CrbError::Busy));
        drop(failure);
        let s = state.borrow();
        assert!(s.writes.is_empty());
        assert_eq!(s.drops, 0);
    }
}
#[test]
#[allow(clippy::drop_non_drop)]
fn in_flight_timeout_never_resets_wipes_replays_or_exposes_output() {
    let (io, state) = io();
    let mut engine = claim(io);
    {
        let mut s = state.borrow_mut();
        s.complete = false;
        s.step = 60;
    }
    let mut out = [0xa5; 32];
    assert_eq!(engine.submit(&COMMAND, &mut out), Err(Error::Storage));
    assert_eq!(state.borrow().commands, vec![COMMAND.to_vec()]);
    assert_eq!(&state.borrow().page[0x80..0x80 + 10], &COMMAND);
    assert_eq!(state.borrow().get32(0x4c), 1);
    let writes = state.borrow().writes.clone();
    assert_eq!(engine.submit(&COMMAND, &mut out), Err(Error::Storage));
    drop(engine);
    assert_eq!(state.borrow().writes, writes);
    assert_eq!(state.borrow().drops, 0);
    assert_eq!(out, [0xa5; 32]);
}
#[test]
fn clock_regression_and_expired_ready_phase_block_before_command_submission() {
    for regress in [true, false] {
        let (io, state) = io();
        let mut engine = claim(io);
        {
            let mut s = state.borrow_mut();
            if regress {
                s.tick = 0;
            } else {
                s.step = 201;
            }
        }
        let mut out = [0xa5; 32];
        assert_eq!(engine.submit(&COMMAND, &mut out), Err(Error::Storage));
        assert!(state.borrow().commands.is_empty());
        let writes = state.borrow().writes.clone();
        assert_eq!(engine.submit(&COMMAND, &mut out), Err(Error::Storage));
        assert_eq!(state.borrow().writes, writes);
        assert_eq!(out, [0xa5; 32]);
    }
}
#[test]
fn changed_buffers_and_malformed_completed_frames_are_terminal_without_output() {
    for variant in 0..5 {
        let (io, state) = io();
        let mut engine = claim(io);
        {
            let mut s = state.borrow_mut();
            match variant {
                0 => s.move_buffer = true,
                1 => s.response[0] = 0,
                2 => s.response[5] = 9,
                3 => s.response[2..6].copy_from_slice(&1025u32.to_be_bytes()),
                _ => s.put32(0x5c, BASE as u32 + 0x1000),
            }
        }
        let mut out = [0xa5; 32];
        assert!(engine.submit(&COMMAND, &mut out).is_err());
        let writes = state.borrow().writes.clone();
        assert_eq!(engine.submit(&COMMAND, &mut out), Err(Error::Storage));
        assert_eq!(state.borrow().writes, writes);
        assert_eq!(out, [0xa5; 32]);
    }
}
