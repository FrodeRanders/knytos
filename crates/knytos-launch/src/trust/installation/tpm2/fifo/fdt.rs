//! Narrow QEMU Arm FIFO discovery: root resources or one simple-bus translation.
//! Other buses/translation depths reject; this is not a kernel firmware backend.
use super::FifoError;

const MAX_BYTES: usize = 1024 * 1024;
const MAX_DEPTH: usize = 32;
const MAX_NODES: usize = 1024;
const MAX_PROPERTIES: usize = 8192;
#[derive(Clone, Copy, Default)]
struct Node<'a> {
    compatible: Option<bool>,
    simple_bus: bool,
    reg: Option<&'a [u8]>,
    ranges: Option<&'a [u8]>,
    address_cells: Option<u32>,
    size_cells: Option<u32>,
    status: Option<bool>,
    children_started: bool,
}
fn word(bytes: &[u8], offset: usize) -> Result<u32, FifoError> {
    Ok(u32::from_be_bytes(
        bytes.get(offset..offset + 4).ok_or(FifoError::Profile)?.try_into().unwrap(),
    ))
}
fn block(bytes: &[u8], offset: usize, length: usize) -> Result<&[u8], FifoError> {
    bytes
        .get(offset..offset.checked_add(length).ok_or(FifoError::Profile)?)
        .ok_or(FifoError::Profile)
}
fn name<'a>(bytes: &'a [u8], offset: &mut usize) -> Result<&'a [u8], FifoError> {
    let tail = bytes.get(*offset..).ok_or(FifoError::Profile)?;
    let end = tail.iter().position(|b| *b == 0).ok_or(FifoError::Profile)?;
    *offset = offset.checked_add(end + 1).ok_or(FifoError::Profile)?;
    Ok(&tail[..end])
}
fn align(offset: usize) -> Result<usize, FifoError> {
    offset.checked_add(3).map(|v| v & !3).ok_or(FifoError::Profile)
}
fn one<T>(slot: &mut Option<T>, value: T) -> Result<(), FifoError> {
    if slot.replace(value).is_some() {
        return Err(FifoError::Profile);
    }
    Ok(())
}
/// Require one enabled `tcg,tpm-tis-mmio`, root cells 2/2, and one aligned 0x5000
/// range, directly or below one enabled 1/1 simple-bus with one 1/2/1 range.
/// `bytes` must be a captured immutable blob with qualified readable backing.
pub fn locality_zero(bytes: &[u8], physical_mask: u64) -> Result<u64, FifoError> {
    if bytes.len() < 40
        || bytes.len() > MAX_BYTES
        || word(bytes, 0)? != 0xd00dfeed
        || word(bytes, 4)? as usize != bytes.len()
        || word(bytes, 20)? != 17
        || word(bytes, 24)? != 16
    {
        return Err(FifoError::Profile);
    }
    let structure_start = word(bytes, 8)? as usize;
    let strings_start = word(bytes, 12)? as usize;
    let reserve_start = word(bytes, 16)? as usize;
    let structure = block(bytes, structure_start, word(bytes, 36)? as usize)?;
    let strings = block(bytes, strings_start, word(bytes, 32)? as usize)?;
    if structure_start < 40
        || structure_start & 3 != 0
        || strings_start < 40
        || reserve_start < 40
        || reserve_start & 7 != 0
        || structure.is_empty()
        || strings.is_empty()
        || !(structure_start + structure.len() <= strings_start
            || strings_start + strings.len() <= structure_start)
    {
        return Err(FifoError::Profile);
    }
    let mut reserve_end = reserve_start;
    loop {
        let entry = block(bytes, reserve_end, 16)?;
        reserve_end += 16;
        if entry == [0; 16] {
            break;
        }
    }
    if !(reserve_end <= structure_start || structure_start + structure.len() <= reserve_start)
        || !(reserve_end <= strings_start || strings_start + strings.len() <= reserve_start)
    {
        return Err(FifoError::Profile);
    }
    let mut stack = [Node::default(); MAX_DEPTH];
    let (mut depth, mut nodes, mut properties, mut offset) = (0, 0, 0, 0);
    let mut selected = None;
    let mut root_ended = false;
    loop {
        let token = word(structure, offset)?;
        offset += 4;
        match token {
            1 => {
                if root_ended || depth == MAX_DEPTH || nodes == MAX_NODES {
                    return Err(FifoError::Profile);
                }
                let node_name = name(structure, &mut offset)?;
                if (depth == 0 && (!node_name.is_empty() || nodes != 0))
                    || (depth != 0 && (node_name.is_empty() || node_name.contains(&b'/')))
                {
                    return Err(FifoError::Profile);
                }
                offset = align(offset)?;
                if depth != 0 {
                    stack[depth - 1].children_started = true;
                }
                stack[depth] = Node::default();
                depth += 1;
                nodes += 1;
            }
            2 => {
                if depth == 0 {
                    return Err(FifoError::Profile);
                }
                let node = stack[depth - 1];
                if node.compatible == Some(true) {
                    if !matches!(depth, 2 | 3) || node.status == Some(false) || selected.is_some() {
                        return Err(FifoError::Profile);
                    }
                    let reg = node.reg.ok_or(FifoError::Profile)?;
                    let (base, length) = if depth == 2 {
                        if reg.len() != 16 {
                            return Err(FifoError::Profile);
                        }
                        (
                            u64::from_be_bytes(reg[..8].try_into().unwrap()),
                            u64::from_be_bytes(reg[8..].try_into().unwrap()),
                        )
                    } else {
                        let parent = stack[depth - 2];
                        if !parent.simple_bus
                            || parent.status == Some(false)
                            || parent.address_cells != Some(1)
                            || parent.size_cells != Some(1)
                            || reg.len() != 8
                        {
                            return Err(FifoError::Profile);
                        }
                        let ranges = parent.ranges.ok_or(FifoError::Profile)?;
                        if ranges.len() != 16 {
                            return Err(FifoError::Profile);
                        }
                        let child = u64::from(word(ranges, 0)?);
                        let physical = u64::from_be_bytes(ranges[4..12].try_into().unwrap());
                        let extent = u64::from(word(ranges, 12)?);
                        let length = u64::from(word(reg, 4)?);
                        let offset = u64::from(word(reg, 0)?)
                            .checked_sub(child)
                            .ok_or(FifoError::Profile)?;
                        if extent == 0
                            || child + extent > 1u64 << 32
                            || offset.checked_add(length).is_none_or(|end| end > extent)
                            || physical
                                .checked_add(extent - 1)
                                .is_none_or(|last| last & !physical_mask != 0)
                        {
                            return Err(FifoError::Profile);
                        }
                        (physical.checked_add(offset).ok_or(FifoError::Profile)?, length)
                    };
                    if base == 0
                        || base & 0xfff != 0
                        || length != 0x5000
                        || base
                            .checked_add(length - 1)
                            .is_none_or(|last| last & !physical_mask != 0)
                    {
                        return Err(FifoError::Profile);
                    }
                    selected = Some(base);
                }
                if depth == 1 {
                    if node.status == Some(false)
                        || node.address_cells != Some(2)
                        || node.size_cells != Some(2)
                    {
                        return Err(FifoError::Profile);
                    }
                    root_ended = true;
                }
                depth -= 1;
            }
            3 => {
                if depth == 0 || properties == MAX_PROPERTIES || stack[depth - 1].children_started {
                    return Err(FifoError::Profile);
                }
                properties += 1;
                let length = word(structure, offset)? as usize;
                let mut key_offset = word(structure, offset + 4)? as usize;
                offset += 8;
                let key = name(strings, &mut key_offset)?;
                if key.is_empty() {
                    return Err(FifoError::Profile);
                }
                let data = block(structure, offset, length)?;
                offset = align(offset + length)?;
                let node = &mut stack[depth - 1];
                match key {
                    b"#address-cells" => {
                        if length != 4 {
                            return Err(FifoError::Profile);
                        }
                        one(&mut node.address_cells, word(data, 0)?)?;
                    }
                    b"#size-cells" => {
                        if length != 4 {
                            return Err(FifoError::Profile);
                        }
                        one(&mut node.size_cells, word(data, 0)?)?;
                    }
                    b"reg" => one(&mut node.reg, data)?,
                    b"ranges" => one(&mut node.ranges, data)?,
                    b"status" => one(&mut node.status, matches!(data, b"okay\0" | b"ok\0"))?,
                    b"compatible" => {
                        if data.is_empty() || data.last() != Some(&0) {
                            return Err(FifoError::Profile);
                        }
                        let mut found = false;
                        for item in data[..data.len() - 1].split(|b| *b == 0) {
                            if item.is_empty() {
                                return Err(FifoError::Profile);
                            }
                            found |= item == b"tcg,tpm-tis-mmio";
                            node.simple_bus |= item == b"simple-bus";
                        }
                        one(&mut node.compatible, found)?;
                    }
                    _ => {}
                }
            }
            4 => {}
            9 => {
                if depth != 0 || !root_ended || nodes == 0 || offset != structure.len() {
                    return Err(FifoError::Profile);
                }
                return selected.ok_or(FifoError::Profile);
            }
            _ => return Err(FifoError::Profile),
        }
    }
}
