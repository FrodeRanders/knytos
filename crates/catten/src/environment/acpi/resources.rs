//! Bounded descriptions from a complete AML `_CRS` buffer, not device grants.
//!
//! The first profile accepts fixed, positively decoded address windows without
//! resource-source tails, fixed Memory32, Decode16 I/O and single-choice IRQs.
//! Everything else rejects the whole template, including dependent alternatives.
//! ACPI 6.6 section 6.4 defines the wire formats. Firmware memory attributes are
//! retained as hints, never selected as CPU mapping attributes here.
//! No allocation, interpreter callback, physical access or incremental visitor.

#[path = "resources/decode.rs"]
mod decode;
#[cfg(test)]
#[path = "resources/tests.rs"]
mod tests;

pub const MAX_TEMPLATE_BYTES: usize = 4096;
pub const MAX_RESOURCES: usize = 64;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ErrorKind {
    Capacity,
    Truncated,
    MissingEndTag,
    TrailingData,
    Checksum,
    DescriptorLength,
    UnsupportedDescriptor(u8),
    UnsupportedConfiguration,
    Reserved,
    Range,
    Conflict,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Error {
    pub offset: usize,
    pub kind: ErrorKind,
}

/// A checked inclusive extent. Length is nonzero and the last byte cannot wrap.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Span {
    pub base: u64,
    pub length: u64,
}

impl Span {
    fn new(base: u64, length: u64, limit: u64) -> Result<Self, ErrorKind> {
        if length == 0 || base.checked_add(length - 1).is_none_or(|last| last > limit) {
            return Err(ErrorKind::Range);
        }
        Ok(Self {
            base,
            length,
        })
    }

    fn overlaps(self, other: Self) -> bool {
        // Only parser-checked spans enter the private result owner.
        self.base <= other.base + (other.length - 1) && other.base <= self.base + (self.length - 1)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MemoryHint {
    Unspecified,
    NonCacheable,
    LegacyCacheable,
    LegacyWriteCombining,
    Prefetchable,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AddressKind {
    Memory {
        writable: bool,
        hint: MemoryHint,
    },
    Io,
    Bus,
}

impl AddressKind {
    fn same_space(self, other: Self) -> bool {
        matches!(
            (self, other),
            (Self::Memory { .. }, Self::Memory { .. })
                | (Self::Io, Self::Io)
                | (Self::Bus, Self::Bus)
        )
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Usage {
    Consumer,
    Producer,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Address {
    pub kind: AddressKind,
    pub usage: Usage,
    pub width: u8,
    /// Secondary-side resource extent, before address translation.
    pub bus: Span,
    pub translation: u64,
    /// Numerically translated extent in the same declared resource space.
    /// This does not decide whether I/O is mapped or port accessed on a platform.
    pub translated: Span,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum InterruptNumber {
    Isa(u8),
    Global(u32),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Trigger {
    Level,
    Edge,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Polarity {
    High,
    Low,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Interrupt {
    pub number: InterruptNumber,
    pub trigger: Trigger,
    pub polarity: Polarity,
    pub shared: bool,
    pub wake_capable: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Resource {
    Address(Address),
    Interrupt(Interrupt),
}

/// Published only after every descriptor, conflict and EndTag check succeeds.
/// Values are descriptions; namespace, topology and driver admission are separate.
#[derive(Debug, PartialEq, Eq)]
pub struct Resources {
    entries: [Option<Resource>; MAX_RESOURCES],
    len: usize,
}

impl Resources {
    /// Zero-based non-EndTag descriptor ordinal, not the Nth interrupt.
    /// Every descriptor accepted by this profile produces exactly one entry.
    pub fn descriptor(&self, index: u32) -> Option<&Resource> {
        self.entries.get(usize::try_from(index).ok()?)?.as_ref()
    }

    pub fn iter(&self) -> impl Iterator<Item = &Resource> {
        self.entries[..self.len].iter().flatten()
    }

    pub fn len(&self) -> usize {
        self.len
    }

    pub fn is_empty(&self) -> bool {
        self.len == 0
    }

    fn push(&mut self, resource: Resource) -> Result<(), ErrorKind> {
        for existing in self.iter() {
            let conflict = match (*existing, resource) {
                (Resource::Address(a), Resource::Address(b)) => {
                    a.kind.same_space(b.kind)
                        && (a.bus.overlaps(b.bus) || a.translated.overlaps(b.translated))
                }
                (Resource::Interrupt(a), Resource::Interrupt(b)) => a.number == b.number,
                _ => false,
            };
            if conflict {
                return Err(ErrorKind::Conflict);
            }
        }
        let entry = self.entries.get_mut(self.len).ok_or(ErrorKind::Capacity)?;
        *entry = Some(resource);
        self.len += 1;
        Ok(())
    }
}

/// No prefix is observable on rejection, including a late unsupported descriptor.
pub fn parse(bytes: &[u8]) -> Result<Resources, Error> {
    let mut result = Resources {
        entries: [None; MAX_RESOURCES],
        len: 0,
    };
    if bytes.len() > MAX_TEMPLATE_BYTES {
        return Err(Error {
            offset: 0,
            kind: ErrorKind::Capacity,
        });
    }
    let mut offset = 0;
    while let Some(&tag) = bytes.get(offset) {
        let start = offset;
        let error = |kind| Error {
            offset: start,
            kind,
        };
        let (header, length) = if tag & 0x80 == 0 {
            (1, usize::from(tag & 7))
        } else {
            let length =
                bytes.get(offset + 1..offset + 3).ok_or_else(|| error(ErrorKind::Truncated))?;
            (3, usize::from(u16::from_le_bytes([length[0], length[1]])))
        };
        offset += header;
        let payload =
            bytes.get(offset..offset + length).ok_or_else(|| error(ErrorKind::Truncated))?;
        offset += length;
        if tag & 0xf8 == 0x78 {
            if tag != 0x79 {
                return Err(error(ErrorKind::DescriptorLength));
            }
            if offset != bytes.len() {
                return Err(error(ErrorKind::TrailingData));
            }
            // A zero EndTag checksum explicitly means checksum not supplied.
            if payload[0] != 0 && bytes.iter().fold(0u8, |sum, b| sum.wrapping_add(*b)) != 0 {
                return Err(error(ErrorKind::Checksum));
            }
            return Ok(result);
        }
        let resource = decode::descriptor(tag, payload).map_err(error)?;
        result.push(resource).map_err(error)?;
    }
    Err(Error {
        offset,
        kind: ErrorKind::MissingEndTag,
    })
}
