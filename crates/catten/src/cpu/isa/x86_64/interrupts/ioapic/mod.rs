mod redirection_table_entry;

use redirection_table_entry::*;

use crate::cpu::isa::{
    interface::interrupts::ExternalInterruptControllerIfce,
    io::{
        IReg32Ifce,
        IoReg32,
        OReg32Ifce,
    },
    lp::{
        InterruptVectorNum,
        LpId,
    },
};

/// IOAPIC Error type
#[derive(Debug)]
pub enum Error {
    InvalidDeliveryMode(u8),
    LpIdOutOfRange(LpId),
    RedirIndexOutOfRange(RedirIdx),
}

/// The IOAPIC retains its programming interface and captured pin bound.
///
/// This interface uses indexed register access via two actual 32-bit MMIO
/// registers: The IOREGSEL register is used to select the register to access, and the actual data
/// read/write is performed using the 32-bit IOWIN register located immediately after it. 64-bit
/// registers are accessed by accessing their sequential lower and higher 32-bit halves in two
/// separate transactions one after another.
///
/// Ref: [IOAPIC - OSDev Wiki](https://wiki.osdev.org/IOAPIC)
pub struct IoApic {
    registers: IoReg32,
    pins: u32,
}

type IoApicRegIdx = u32;
pub type RedirIdx = u32;
impl IoApic {
    //const ARB_REG_IDX: u32 = 2;
    const ID_REG_IDX: u32 = 0;
    const IOWIN_MMIO_BYTE_OFFSET: u16 = 0x10;
    const REDIR_TABLE_BASE_IDX: u32 = 16;
    const VER_ENTRY_MAX_REG_IDX: u32 = 1;

    fn read32(&self, reg_idx: IoApicRegIdx) -> u32 {
        unsafe {
            self.registers.write(reg_idx);
            (self.registers + Self::IOWIN_MMIO_BYTE_OFFSET).read()
        }
    }

    fn write32(&mut self, reg_idx: IoApicRegIdx, value: u32) {
        unsafe {
            self.registers.write(reg_idx);
            (self.registers + Self::IOWIN_MMIO_BYTE_OFFSET).write(value);
        }
    }

    fn read64(&self, reg_idx: IoApicRegIdx) -> u64 {
        let low = self.read32(reg_idx) as u64;
        let high = self.read32(reg_idx + 1) as u64;
        low | (high << 32)
    }

    fn write64(&mut self, reg_idx: IoApicRegIdx, value: u64) {
        let low = value as u32;
        let high = (value >> 32) as u32;
        // Serialize both halves with the source masked. Publish the final low
        // word (including unmask) only after its full destination is installed.
        self.write32(reg_idx, low | (1 << 16));
        self.write32(reg_idx + 1, high);
        self.write32(reg_idx, low);
    }

    pub fn get_redirection_entry(&self, index: RedirIdx) -> Result<IoApicRedirEntry, Error> {
        if index >= self.pins {
            return Err(Error::RedirIndexOutOfRange(index));
        }
        let redir_entry = self.read64(Self::REDIR_TABLE_BASE_IDX + index * 2);
        Ok(IoApicRedirEntry::from(redir_entry))
    }

    pub fn set_redirection_entry(
        &mut self,
        index: RedirIdx,
        entry: IoApicRedirEntry,
    ) -> Result<(), Error> {
        const REDIR_SIZE_IN_IOAPIC_REGS: u32 = 2;

        if index >= self.pins {
            Err(Error::RedirIndexOutOfRange(index))
        } else {
            self.write64(Self::REDIR_TABLE_BASE_IDX + index * REDIR_SIZE_IN_IOAPIC_REGS, entry.0);
            Ok(())
        }
    }
}

impl IoApic {
    /// Hardware adapter: prepare only the BSP-captured descriptor. Device MMIO
    /// mappings and intermediate-table charges remain owned by the kernel root
    /// for the whole boot; no CPU-frame owner is adopted from this address.
    pub fn prepare(
        descriptor: crate::environment::acpi::sdt::madt::ioapic::Descriptor,
    ) -> (Self, crate::environment::acpi::sdt::madt::ioapic::PinRange) {
        let mut controller = Self {
            registers: IoReg32::Mmio(crate::memory::PAddr::from(descriptor.address)),
            pins: 0,
        };
        controller.map_mmio();
        let range = descriptor
            .qualify(
                controller.read32(Self::ID_REG_IDX),
                controller.read32(Self::VER_ENTRY_MAX_REG_IDX),
            )
            .expect("advertised IOAPIC hardware rejected");
        controller.pins = range.count();
        (controller, range)
    }

    /// Map the controller's MMIO register block into the kernel address space.
    /// Limine only HHDM-maps RAM, so the redirection table must be reachable
    /// before the first access.
    fn map_mmio(&mut self) {
        use crate::memory::KERNEL_AS;
        if let IoReg32::Mmio(address) = self.registers {
            let base = <crate::memory::PAddr as Into<usize>>::into(address);
            KERNEL_AS.lock().map_mmio_region(base, 0x1000).expect("failed to map IOAPIC MMIO");
        }
    }
}

impl ExternalInterruptControllerIfce for IoApic {
    type EicPinNum = u32;
    type Error = Error;

    fn init(&mut self) {
        assert_ne!(self.pins, 0, "IOAPIC must be prepared before use");
    }

    fn setup_ext_int(
        &mut self,
        lp: LpId,
        vector: InterruptVectorNum,
        pin_num: Self::EicPinNum,
        active_low: bool,
        level_triggered: bool,
        mask_state: bool,
    ) -> Result<(), Self::Error> {
        let dest = super::x2apic::X2Apic::physical_apic_id(lp).ok_or(Error::LpIdOutOfRange(lp))?;
        let mut entry = IoApicRedirEntry::default();
        entry.set_vector(vector);
        entry.set_delivery_mode(IoApicDeliveryMode::Fixed);
        entry.set_dest_mode(false);
        entry.set_pin_polarity(active_low);
        entry.set_trigger_mode(level_triggered);
        entry.set_destination(dest as LpId)?;
        entry.set_mask_state(mask_state);
        self.set_redirection_entry(pin_num, entry)
    }

    fn set_ext_int_mask_state(
        &mut self,
        pin_num: Self::EicPinNum,
        mask_state: bool,
    ) -> Result<(), Self::Error> {
        let mut entry = self.get_redirection_entry(pin_num)?;
        entry.set_mask_state(mask_state);
        self.set_redirection_entry(pin_num, entry)
    }
}
