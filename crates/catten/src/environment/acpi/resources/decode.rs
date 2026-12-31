use super::{
    Address,
    AddressKind,
    ErrorKind,
    Interrupt,
    InterruptNumber,
    MemoryHint,
    Polarity,
    Resource,
    Span,
    Trigger,
    Usage,
};

fn integer(bytes: &[u8]) -> u64 {
    let mut word = [0; 8];
    word[..bytes.len()].copy_from_slice(bytes);
    u64::from_le_bytes(word)
}

pub(super) fn descriptor(tag: u8, bytes: &[u8]) -> Result<Resource, ErrorKind> {
    match tag {
        0x22 | 0x23 => irq(bytes),
        0x47 => io(bytes),
        0x86 => fixed_memory(bytes),
        0x87 => address(bytes, 4),
        0x88 => address(bytes, 2),
        0x89 => extended_irq(bytes),
        0x8a => address(bytes, 8),
        _ => Err(ErrorKind::UnsupportedDescriptor(tag)),
    }
}

fn address(bytes: &[u8], width: usize) -> Result<Resource, ErrorKind> {
    let fixed_length = 3 + 5 * width;
    if bytes.len() < fixed_length {
        return Err(ErrorKind::DescriptorLength);
    }
    if bytes.len() != fixed_length {
        // Source/index tails need namespace resolution, not silent removal.
        return Err(ErrorKind::UnsupportedConfiguration);
    }
    let flags = bytes[1];
    if flags & 0xf0 != 0 {
        return Err(ErrorKind::Reserved);
    }
    if flags & 0x0e != 0x0c {
        // Fixed min/max and positive decode only; no allocation alternatives.
        return Err(ErrorKind::UnsupportedConfiguration);
    }
    let kind = match (bytes[0], bytes[2]) {
        (0, memory_flags) if memory_flags & !7 == 0 => AddressKind::Memory {
            writable: memory_flags & 1 != 0,
            hint: match (memory_flags >> 1) & 3 {
                0 => MemoryHint::NonCacheable,
                1 => MemoryHint::LegacyCacheable,
                2 => MemoryHint::LegacyWriteCombining,
                _ => MemoryHint::Prefetchable,
            },
        },
        // Entire-range, static, dense I/O only; no ISA alias or type conversion.
        (1, 3) => AddressKind::Io,
        (2, 0) => AddressKind::Bus,
        _ => return Err(ErrorKind::UnsupportedConfiguration),
    };
    let fields = &bytes[3..];
    let granularity = integer(&fields[..width]);
    if granularity != 0 {
        return Err(ErrorKind::UnsupportedConfiguration);
    }
    let minimum = integer(&fields[width..2 * width]);
    let maximum = integer(&fields[2 * width..3 * width]);
    let translation = integer(&fields[3 * width..4 * width]);
    let length = integer(&fields[4 * width..5 * width]);
    let bus = Span::new(minimum, length, maximum)?;
    if minimum + (length - 1) != maximum {
        return Err(ErrorKind::Range);
    }
    let translated =
        Span::new(minimum.checked_add(translation).ok_or(ErrorKind::Range)?, length, u64::MAX)?;
    if kind == AddressKind::Bus && (maximum > 255 || translation != 0) {
        return Err(ErrorKind::UnsupportedConfiguration);
    }
    Ok(Resource::Address(Address {
        kind,
        usage: if flags & 1 == 0 {
            Usage::Producer
        } else {
            Usage::Consumer
        },
        width: (width * 8) as u8,
        bus,
        translation,
        translated,
    }))
}

fn fixed_memory(bytes: &[u8]) -> Result<Resource, ErrorKind> {
    if bytes.len() != 9 {
        return Err(ErrorKind::DescriptorLength);
    }
    if bytes[0] & !1 != 0 {
        return Err(ErrorKind::Reserved);
    }
    let span = Span::new(integer(&bytes[1..5]), integer(&bytes[5..9]), u64::from(u32::MAX))?;
    Ok(Resource::Address(Address {
        kind: AddressKind::Memory {
            writable: bytes[0] != 0,
            hint: MemoryHint::Unspecified,
        },
        usage: Usage::Consumer,
        width: 32,
        bus: span,
        translation: 0,
        translated: span,
    }))
}

fn io(bytes: &[u8]) -> Result<Resource, ErrorKind> {
    if bytes.len() != 7 {
        return Err(ErrorKind::DescriptorLength);
    }
    if bytes[0] & !1 != 0 {
        return Err(ErrorKind::Reserved);
    }
    let minimum = integer(&bytes[1..3]);
    if bytes[0] != 1 || minimum != integer(&bytes[3..5]) {
        return Err(ErrorKind::UnsupportedConfiguration);
    }
    let alignment = u64::from(bytes[5]);
    if alignment != 0 && (!alignment.is_power_of_two() || !minimum.is_multiple_of(alignment)) {
        return Err(ErrorKind::UnsupportedConfiguration);
    }
    let span = Span::new(minimum, u64::from(bytes[6]), u64::from(u16::MAX))?;
    Ok(Resource::Address(Address {
        kind: AddressKind::Io,
        usage: Usage::Consumer,
        width: 16,
        bus: span,
        translation: 0,
        translated: span,
    }))
}

fn irq(bytes: &[u8]) -> Result<Resource, ErrorKind> {
    // The small descriptor header itself encodes exactly two or three bytes.
    let mask = u16::from_le_bytes([bytes[0], bytes[1]]);
    if mask.count_ones() != 1 {
        return Err(ErrorKind::UnsupportedConfiguration);
    }
    let flags = bytes.get(2).copied().unwrap_or(1);
    if flags & !0x39 != 0 || !matches!(flags & 9, 1 | 8) {
        return Err(ErrorKind::UnsupportedConfiguration);
    }
    Ok(Resource::Interrupt(Interrupt {
        number: InterruptNumber::Isa(mask.trailing_zeros() as u8),
        trigger: if flags & 1 != 0 {
            Trigger::Edge
        } else {
            Trigger::Level
        },
        polarity: if flags & 8 != 0 {
            Polarity::Low
        } else {
            Polarity::High
        },
        shared: flags & 0x10 != 0,
        wake_capable: flags & 0x20 != 0,
    }))
}

fn extended_irq(bytes: &[u8]) -> Result<Resource, ErrorKind> {
    if bytes.len() < 2 || bytes.len() < 2 + usize::from(bytes[1]) * 4 {
        return Err(ErrorKind::DescriptorLength);
    }
    if bytes[0] & !0x1f != 0 {
        return Err(ErrorKind::Reserved);
    }
    if bytes[0] & 1 == 0 || bytes[1] != 1 || bytes.len() != 6 {
        // Multiple numbers are choices, not an instruction to select the first.
        // A resource-source tail likewise cannot be treated as a direct GSI.
        return Err(ErrorKind::UnsupportedConfiguration);
    }
    Ok(Resource::Interrupt(Interrupt {
        number: InterruptNumber::Global(integer(&bytes[2..6]) as u32),
        trigger: if bytes[0] & 2 != 0 {
            Trigger::Edge
        } else {
            Trigger::Level
        },
        polarity: if bytes[0] & 4 != 0 {
            Polarity::Low
        } else {
            Polarity::High
        },
        shared: bytes[0] & 8 != 0,
        wake_capable: bytes[0] & 0x10 != 0,
    }))
}
