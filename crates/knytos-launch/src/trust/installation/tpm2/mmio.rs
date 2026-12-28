//! Platform-owned, bounded MMIO and monotonic clock boundary for TPM transports.
pub const PAGE_BYTES: usize = 4096;

/// Own the mapped locality-zero page and clock source. Implement access widths,
/// device ordering and mapping retention for the actual platform. No destructor
/// may release a mapping/locality after uncertain hardware progress.
pub trait Registers {
    fn read8(&mut self, offset: usize) -> u8;
    fn write8(&mut self, offset: usize, value: u8);
    fn read32(&mut self, offset: usize) -> u32;
    fn write32(&mut self, offset: usize, value: u32);
    fn ticks(&mut self) -> u64;
    fn barrier(&mut self);
}
