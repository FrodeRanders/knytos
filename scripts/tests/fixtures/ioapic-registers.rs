//! Host indexed-register model around the production I/O APIC adapter.
#![allow(dead_code)]

use std::sync::{Mutex, MutexGuard};
pub struct HostMutex<T>(Mutex<T>);
impl<T> HostMutex<T> {
    pub const fn new(value: T) -> Self { Self(Mutex::new(value)) }
    pub fn lock(&self) -> MutexGuard<'_, T> {
        self.0.lock().unwrap_or_else(std::sync::PoisonError::into_inner)
    }
}

struct Model {
    selected: u32,
    registers: [u32; 256],
    operations: Vec<(bool, u32, u32)>,
    maps: usize,
    fail_map: bool,
}
static MODEL: HostMutex<Model> = HostMutex::new(Model {
    selected: 0, registers: [0; 256], operations: Vec::new(), maps: 0, fail_map: false,
});

mod memory {
    #[derive(Clone, Copy)] pub struct PAddr(pub u64);
    impl From<u64> for PAddr { fn from(value: u64) -> Self { Self(value) } }
    impl From<PAddr> for usize { fn from(value: PAddr) -> Self { value.0 as usize } }
    pub struct Space;
    impl Space {
        pub fn map_mmio_region(&mut self, base: usize, bytes: usize) -> Result<(), ()> {
            assert_eq!((base, bytes), (0xfec0_0000, 4096));
            let mut model = crate::MODEL.lock(); model.maps += 1;
            if model.fail_map { Err(()) } else { Ok(()) }
        }
    }
    pub static KERNEL_AS: crate::HostMutex<Space> = crate::HostMutex::new(Space);
}
mod klib {
    #[path = "@ROOT@/crates/catten/src/klib/bitwise.rs"] pub mod bitwise;
}
mod environment { pub mod acpi { pub mod sdt { pub mod madt {
    #[path = "@ROOT@/crates/catten/src/environment/acpi/sdt/madt/ioapic.rs"] pub mod ioapic;
}}}}
mod cpu {
    pub mod interrupt_routing { pub type InterruptHandler = extern "C" fn(u8); }
    pub mod isa {
        pub mod lp { pub type LpId = u32; pub type InterruptVectorNum = u8; }
        pub mod interface {
            #[path = "@ROOT@/crates/catten/src/cpu/isa/interface/interrupts/mod.rs"] pub mod interrupts;
        }
        pub mod io {
            #[derive(Clone, Copy)] pub enum IoReg32 { Mmio(crate::memory::PAddr), IoPort(u16) }
            pub trait IReg32Ifce { unsafe fn read(&self) -> u32; }
            pub trait OReg32Ifce { unsafe fn write(&self, value: u32); }
            impl core::ops::Add<u16> for IoReg32 {
                type Output = Self;
                fn add(self, offset: u16) -> Self {
                    match self { Self::Mmio(base) => Self::Mmio(crate::memory::PAddr(base.0 + u64::from(offset))), _ => panic!() }
                }
            }
            impl IReg32Ifce for IoReg32 {
                unsafe fn read(&self) -> u32 {
                    let Self::Mmio(base) = self else { panic!() };
                    assert_eq!(base.0, 0xfec0_0010);
                    let mut model = crate::MODEL.lock();
                    let index = model.selected; let value = model.registers[index as usize];
                    model.operations.push((false, index, value)); value
                }
            }
            impl OReg32Ifce for IoReg32 {
                unsafe fn write(&self, value: u32) {
                    let Self::Mmio(base) = self else { panic!() };
                    let mut model = crate::MODEL.lock();
                    match base.0 {
                        0xfec0_0000 => { assert!(value < 256); model.selected = value; }
                        0xfec0_0010 => {
                            let index = model.selected;
                            model.operations.push((true, index, value)); model.registers[index as usize] = value;
                        }
                        _ => panic!("access outside advertised window"),
                    }
                }
            }
        }
        pub mod interrupts {
            pub mod x2apic {
                pub struct X2Apic;
                impl X2Apic {
                    pub fn physical_apic_id(lp: u32) -> Option<u32> {
                        match lp { 0 => Some(2), 1 => Some(7), _ => None }
                    }
                }
            }
            #[path = "@IOAPIC@"] pub mod ioapic;
        }
    }
}

use cpu::isa::{interface::interrupts::ExternalInterruptControllerIfce, interrupts::ioapic::IoApic};
use environment::acpi::sdt::madt::ioapic::Descriptor;

fn reset() -> Descriptor {
    let mut model = MODEL.lock();
    model.selected = 0; model.registers.fill(0); model.operations.clear();
    model.maps = 0; model.fail_map = false;
    model.registers[0] = 2 << 24; model.registers[1] = 23 << 16 | 0x20;
    Descriptor { id: 2, address: 0xfec0_0000, gsi_base: 0 }
}

#[test]
fn destination_and_control_survive_masked_half_word_publication() {
    let descriptor = reset(); let (mut controller, range) = IoApic::prepare(descriptor);
    assert_eq!(range.count(), 24); MODEL.lock().operations.clear();
    controller.setup_ext_int(1, 72, 23, true, true, false).unwrap();
    let low = 72 | (1 << 13) | (1 << 15); let high = 7 << 24;
    assert_eq!(MODEL.lock().operations, [(true, 62, low | 1<<16), (true, 63, high), (true, 62, low)]);
    let entry = controller.get_redirection_entry(23).unwrap();
    assert_eq!(entry.0, (u64::from(high) << 32) | u64::from(low));
    for masked in [true, false] {
        controller.set_ext_int_mask_state(23, masked).unwrap();
        let entry = controller.get_redirection_entry(23).unwrap();
        assert_eq!(entry.0 >> 32, u64::from(high));
        assert_eq!(entry.0 as u32 & !(1<<16), low);
        assert_eq!(entry.is_masked(), masked);
    }
}

#[test]
fn invalid_pin_rejects_before_any_indexed_register_access() {
    let descriptor = reset(); let (mut controller, _) = IoApic::prepare(descriptor);
    MODEL.lock().operations.clear();
    for pin in [24, 120, u32::MAX] {
        assert!(controller.get_redirection_entry(pin).is_err());
        assert!(controller.set_ext_int_mask_state(pin, true).is_err());
        assert!(controller.setup_ext_int(0, 72, pin, false, true, false).is_err());
    }
    assert!(MODEL.lock().operations.is_empty());
}

#[test]
fn failed_mapping_and_hardware_identity_never_publish_or_redirect() {
    let descriptor = reset(); MODEL.lock().fail_map = true;
    assert!(std::panic::catch_unwind(|| IoApic::prepare(descriptor)).is_err());
    assert!(MODEL.lock().operations.is_empty());
    let descriptor = reset(); MODEL.lock().registers[0] = 3 << 24;
    assert!(std::panic::catch_unwind(|| IoApic::prepare(descriptor)).is_err());
    assert!(MODEL.lock().operations.iter().all(|(write, _, _)| !write));
}
