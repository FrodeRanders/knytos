//! BSP-only native CRB boundary. The kernel address space owns one permanent
//! supervisor/NX/uncached mapping; this owner borrows that page and retains the
//! complete command engine/locality and locked NV state for the boot lifetime.
use core::sync::atomic::{
    AtomicBool,
    Ordering,
};

use knytos_launch::trust::installation::{
    Record,
    tpm2::{
        crb::Crb,
        fence::{
            FencedNv,
            PendingFence,
        },
        mmio::{
            PAGE_BYTES,
            Registers,
        },
        recipient::InstalledSnapshot,
    },
};

use crate::{
    cpu::isa::{
        interface::memory::{
            AddressSpaceInterface,
            MemoryMapping,
            PageType,
        },
        lp::ops,
        timers::tsc,
    },
    memory::{
        KERNEL_AS,
        PAddr,
        linear::address_map::{
            LA_MAP,
            RegionType,
        },
    },
};
static CLAIMED: AtomicBool = AtomicBool::new(false);
static AUTH: [u8; 32] = [55; 32];
const INDICES: [u32; 3] = [0x1500040, 0x1500041, 0x1500042];
struct MmioPage {
    virtual_base: usize,
}
impl Registers for MmioPage {
    fn read8(&mut self, offset: usize) -> u8 {
        assert!(offset < PAGE_BYTES);
        unsafe { core::ptr::read_volatile((self.virtual_base + offset) as *const u8) }
    }

    fn write8(&mut self, offset: usize, value: u8) {
        assert!(offset < PAGE_BYTES);
        unsafe { core::ptr::write_volatile((self.virtual_base + offset) as *mut u8, value) }
    }

    fn read32(&mut self, offset: usize) -> u32 {
        assert!(offset <= PAGE_BYTES - 4 && offset & 3 == 0);
        unsafe { core::ptr::read_volatile((self.virtual_base + offset) as *const u32) }
    }

    fn write32(&mut self, offset: usize, value: u32) {
        assert!(offset <= PAGE_BYTES - 4 && offset & 3 == 0);
        unsafe { core::ptr::write_volatile((self.virtual_base + offset) as *mut u32, value) }
    }

    fn ticks(&mut self) -> u64 {
        tsc::rdtsc()
    }

    fn barrier(&mut self) {
        core::sync::atomic::fence(Ordering::SeqCst);
    }
}
pub(crate) struct CapturedTpm {
    _fence: FencedNv<'static, Crb<MmioPage>>,
    snapshot: InstalledSnapshot,
}
impl CapturedTpm {
    pub(super) fn record(&self) -> &Record {
        self.snapshot.record()
    }
}
pub(super) fn capture() -> CapturedTpm {
    assert!(
        ops::get_lp_id() == 0 && !ops::get_int_state(),
        "[boot handoff fixture] TPM requires masked BSP context"
    );
    assert!(
        CLAIMED.compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire).is_ok(),
        "[boot handoff fixture] TPM already claimed"
    );
    let base = crate::environment::acpi::sdt::tpm2::crb_base().unwrap_or_else(|error| {
        panic!("[boot handoff fixture] TPM descriptor rejected: {error:?}")
    });
    let frequency = crate::environment::boot_protocol::limine::TSC_FREQUENCY_REQUEST
        .response()
        .expect("TPM counter frequency")
        .frequency;
    let virtual_base = {
        let mut kernel = KERNEL_AS.lock();
        let region = (*LA_MAP.get_region(RegionType::KernelMmio)).into();
        let address = kernel.find_free_region(1, region).expect("TPM MMIO virtual reservation");
        // A fresh device alias avoids trusting an inherited HHDM cache/permission
        // type. No data frame is allocated, zeroed, adopted or released here.
        kernel
            .map_existing_page(MemoryMapping {
                vaddr: address,
                paddr: PAddr::from(base),
                page_type: PageType::Mmio,
            })
            .expect("TPM MMIO mapping");
        address.into()
    };
    // Release the address-space/IRQ guard before locality/control polling. The
    // caller's masked state is preserved; no interrupt is enabled for progress.
    let io = MmioPage {
        virtual_base,
    };
    let engine = match Crb::claim(io, base, frequency) {
        Ok(owner) => owner,
        Err(retained) => {
            let error = retained.error();
            let _retained = retained;
            panic!("[boot handoff fixture] TPM CRB rejected: {error:?}");
        }
    };
    let pending = PendingFence::new(engine, INDICES, &AUTH).expect("TPM index profile");
    let mut fence = match pending.adopt_locked() {
        Ok(owner) => owner,
        Err(retained) => {
            let error = retained.error();
            let _retained = retained;
            panic!("[boot handoff fixture] TPM locked state rejected: {error:?}");
        }
    };
    let snapshot = fence
        .installed_snapshot()
        .unwrap_or_else(|error| panic!("[boot handoff fixture] TPM snapshot rejected: {error:?}"));
    let pcr = fence
        .pcr_snapshot()
        .unwrap_or_else(|error| panic!("[boot handoff fixture] TPM PCR rejected: {error:?}"));
    crate::logln!(
        "[boot handoff fixture] TPM locked snapshot counter={} PCR-update={}",
        snapshot.counter(),
        pcr.update_counter
    );
    CapturedTpm {
        _fence: fence,
        snapshot,
    }
}
