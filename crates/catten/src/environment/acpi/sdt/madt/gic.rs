//! Bounded, allocation-free MADT subset for the current GICv3 driver.
//!
//! Firmware backing/capture is the caller's responsibility. No MMIO occurs
//! during parsing. Unsupported multiplicity is rejected, never first-wins.

pub const MAX_CPUS: usize = 256;
pub const RD_BYTES: u64 = 0x2_0000;
const AFFINITY_MASK: u64 = 0xff_00ff_ffff;
const MAX_RANGE: u64 = 0x400_0000;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Table,
    Entry,
    Missing,
    Duplicate,
    Unsupported,
    Address,
    Cpu,
    Redistributor,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Span {
    pub base: u64,
    pub bytes: u64,
}

impl Span {
    fn new(base: u64, bytes: u64, alignment: u64, mask: u64) -> Result<Self, Error> {
        let last = base
            .checked_add(bytes)
            .and_then(|end| end.checked_sub(1))
            .filter(|_| bytes != 0)
            .ok_or(Error::Address)?;
        if base == 0 || !base.is_multiple_of(alignment) || base & !mask != 0 || last & !mask != 0 {
            return Err(Error::Address);
        }
        Ok(Self {
            base,
            bytes,
        })
    }

    fn overlaps(self, other: Self) -> bool {
        self.base < other.base + other.bytes && other.base < self.base + self.bytes
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct MsiFrame {
    pub span: Span,
    /// Firmware override; None means read MSI_TYPER from the advertised frame.
    pub spi: Option<(u32, u32)>,
}

pub fn spi_range(base: u32, count: u32) -> Result<(u32, u32), Error> {
    if base < 32 || count == 0 || count > 64 || base.checked_add(count).is_none_or(|end| end > 1020)
    {
        return Err(Error::Unsupported);
    }
    Ok((base, count))
}

#[derive(Clone, Copy, Debug, Default)]
struct Cpu {
    uid: u32,
    affinity: u64,
    enabled: bool,
    redistributor: u64,
}

#[derive(Debug)]
pub struct Resources {
    pub distributor: Span,
    pub its: Option<Span>,
    pub msi: Option<MsiFrame>,
    range: Option<Span>,
    cpus: [Cpu; MAX_CPUS],
    count: usize,
}

impl Resources {
    /// Resolve by MPIDR affinity, never Aff0/LP-number arithmetic. The callback
    /// maps only the supplied complete frame as Device memory and reads TYPER.
    /// The finite advertised range bounds all discovery reads. No control write
    /// is permitted until an exact affinity and frame geometry are confirmed.
    pub fn redistributor(
        &self,
        mpidr: u64,
        mut typer: impl FnMut(Span) -> Result<u64, Error>,
    ) -> Result<u64, Error> {
        let affinity = mpidr & AFFINITY_MASK;
        let cpu = self.cpus[..self.count]
            .iter()
            .find(|cpu| cpu.enabled && cpu.affinity == affinity)
            .ok_or(Error::Cpu)?;
        let expected = ((affinity >> 8) & 0xff00_0000) | (affinity & 0xff_ffff);
        if let Some(range) = self.range {
            let end = range.base + range.bytes;
            let mut base = range.base;
            while base.checked_add(RD_BYTES).is_some_and(|next| next <= end) {
                let value = typer(Span {
                    base,
                    bytes: RD_BYTES,
                })?;
                // VLPIS adds two frames. This driver supports the v3 two-frame
                // geometry only, even when the distributor supports v4 too.
                if value & (1 << 1) != 0 {
                    return Err(Error::Unsupported);
                }
                if value >> 32 == expected {
                    return Ok(base);
                }
                if value & (1 << 4) != 0 {
                    // Last
                    break;
                }
                base += RD_BYTES;
            }
            Err(Error::Redistributor)
        } else {
            let span = Span {
                base: cpu.redistributor,
                bytes: RD_BYTES,
            };
            let value = typer(span)?;
            if value & (1 << 1) != 0 || value >> 32 != expected {
                return Err(Error::Redistributor);
            }
            Ok(span.base)
        }
    }
}

fn u16_at(bytes: &[u8], offset: usize) -> u16 {
    u16::from_le_bytes(bytes[offset..offset + 2].try_into().unwrap())
}
fn u32_at(bytes: &[u8], offset: usize) -> u32 {
    u32::from_le_bytes(bytes[offset..offset + 4].try_into().unwrap())
}
fn u64_at(bytes: &[u8], offset: usize) -> u64 {
    u64::from_le_bytes(bytes[offset..offset + 8].try_into().unwrap())
}

/// Require a complete checksum-valid MADT, one GICv3 distributor, at least one
/// enabled GICC, and either one GICR range or exact per-CPU GICC addresses.
/// One optional ITS and one optional non-secure v2m frame are supported. Other
/// ACPI entry types remain extensible but must have complete entry boundaries.
pub fn parse(bytes: &[u8], physical_mask: u64) -> Result<Resources, Error> {
    if !(44..=65536).contains(&bytes.len())
        || &bytes[..4] != b"APIC"
        || u32_at(bytes, 4) as usize != bytes.len()
        || bytes.iter().fold(0u8, |sum, byte| sum.wrapping_add(*byte)) != 0
    {
        return Err(Error::Table);
    }
    let mut distributor = None;
    let mut range = None;
    let mut its = None;
    let mut msi = None;
    let mut cpus = [Cpu::default(); MAX_CPUS];
    let mut count = 0;
    let mut offset = 44;
    while offset < bytes.len() {
        let header = bytes.get(offset..offset + 2).ok_or(Error::Entry)?;
        let length = usize::from(header[1]);
        if length < 2 {
            return Err(Error::Entry);
        }
        let entry = bytes.get(offset..offset + length).ok_or(Error::Entry)?;
        let minimum = match entry[0] {
            0xb => 80,
            0xc | 0xd => 24,
            0xe => 16,
            0xf => 20,
            _ => 2,
        };
        if entry.len() < minimum {
            return Err(Error::Entry);
        }
        match entry[0] {
            0xb => {
                if count == MAX_CPUS {
                    return Err(Error::Unsupported);
                }
                let cpu = Cpu {
                    uid: u32_at(entry, 8),
                    affinity: u64_at(entry, 68),
                    enabled: u32_at(entry, 12) & 1 != 0,
                    redistributor: u64_at(entry, 60),
                };
                if cpu.affinity & !AFFINITY_MASK != 0 {
                    return Err(Error::Cpu);
                }
                if cpus[..count]
                    .iter()
                    .any(|old| old.uid == cpu.uid || old.affinity == cpu.affinity)
                {
                    return Err(Error::Duplicate);
                }
                cpus[count] = cpu;
                count += 1;
            }
            0xc => {
                if distributor.is_some() {
                    return Err(Error::Duplicate);
                }
                // No hardware-version fallback; the current profile is v3.
                if entry[20] != 3 || u32_at(entry, 16) != 0 {
                    return Err(Error::Unsupported);
                }
                distributor = Some(Span::new(u64_at(entry, 8), 0x1_0000, 0x1_0000, physical_mask)?);
            }
            0xd => {
                if msi.is_some() {
                    return Err(Error::Unsupported);
                }
                let flags = u32_at(entry, 16);
                if flags & !1 != 0 {
                    return Err(Error::Unsupported);
                }
                let spi = if flags & 1 != 0 {
                    Some(spi_range(u16_at(entry, 22).into(), u16_at(entry, 20).into())?)
                } else {
                    None
                };
                msi = Some(MsiFrame {
                    span: Span::new(u64_at(entry, 8), 0x1000, 0x1000, physical_mask)?,
                    spi,
                });
            }
            0xe => {
                if range.is_some() {
                    return Err(Error::Unsupported);
                }
                let size = u64::from(u32_at(entry, 12));
                if !(RD_BYTES..=MAX_RANGE).contains(&size) || !size.is_multiple_of(RD_BYTES) {
                    return Err(Error::Unsupported);
                }
                range = Some(Span::new(u64_at(entry, 4), size, 0x1_0000, physical_mask)?);
            }
            0xf => {
                if its.is_some() {
                    return Err(Error::Unsupported);
                }
                its = Some(Span::new(u64_at(entry, 8), 0x2_0000, 0x1000, physical_mask)?);
            }
            _ => {}
        }
        offset += length;
    }
    let distributor = distributor.ok_or(Error::Missing)?;
    if !cpus[..count].iter().any(|cpu| cpu.enabled) {
        return Err(Error::Missing);
    }
    // At most four shared spans; reject aliases before any device access.
    let shared = [Some(distributor), range, its, msi.map(|frame| frame.span)];
    for (i, span) in shared.iter().enumerate() {
        if let Some(span) = span {
            for other in shared[..i].iter().flatten() {
                if span.overlaps(*other) {
                    return Err(Error::Address);
                }
            }
        }
    }
    if range.is_none() {
        for (i, cpu) in cpus[..count].iter().enumerate().filter(|(_, cpu)| cpu.enabled) {
            let span = Span::new(cpu.redistributor, RD_BYTES, 0x1_0000, physical_mask)?;
            if shared.iter().flatten().any(|other| span.overlaps(*other))
                || cpus[..i].iter().filter(|old| old.enabled).any(|old| {
                    span.overlaps(Span {
                        base: old.redistributor,
                        bytes: RD_BYTES,
                    })
                })
            {
                return Err(Error::Address);
            }
        }
    } // GICR presence explicitly makes GICC base fields inapplicable (ACPI).
    Ok(Resources {
        distributor,
        range,
        its,
        msi,
        cpus,
        count,
    })
}

#[cfg(test)]
#[path = "gic_tests.rs"]
mod tests;
