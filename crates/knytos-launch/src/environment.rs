//! Bounded application environment in the existing read-only launch manifest.
//! The record is application data; it delegates no capability or resource class.
pub const KEY: u64 = crate::manifest_key(b"env");
pub const MAGIC: &[u8; 8] = b"KENV0001";
pub const HEADER_LEN: usize = 12;
pub const MAX_BYTES: usize = crate::MANIFEST_DATA_CAPACITY;
pub const MAX_ENTRIES: usize = 128;
pub const MAX_KEY: usize = 256;
pub const MAX_VALUE: usize = 4096;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Entry<'a> {
    pub key: &'a [u8],
    pub value: &'a [u8],
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Invalid,
    Duplicate,
    TooLarge,
    OutputTooSmall,
}

fn valid(entry: Entry<'_>) -> bool {
    !entry.key.is_empty()
        && entry.key.len() <= MAX_KEY
        && entry.value.len() <= MAX_VALUE
        && !entry.key.iter().any(|b| *b == 0 || *b == b'=')
        && !entry.value.contains(&0)
}

pub fn encoded_len(entries: &[Entry<'_>]) -> Result<usize, Error> {
    if entries.len() > MAX_ENTRIES {
        return Err(Error::TooLarge);
    }
    let mut size = HEADER_LEN;
    for (index, entry) in entries.iter().copied().enumerate() {
        if !valid(entry) {
            return Err(Error::Invalid);
        }
        if entries[..index].iter().any(|previous| previous.key == entry.key) {
            return Err(Error::Duplicate);
        }
        size = size.checked_add(4 + entry.key.len() + entry.value.len()).ok_or(Error::TooLarge)?;
    }
    if size > MAX_BYTES {
        return Err(Error::TooLarge);
    }
    Ok(size)
}

/// Validate the complete input and output capacity before writing any byte.
pub fn encode(entries: &[Entry<'_>], output: &mut [u8]) -> Result<usize, Error> {
    let size = encoded_len(entries)?;
    if output.len() < size {
        return Err(Error::OutputTooSmall);
    }
    output[..8].copy_from_slice(MAGIC);
    output[8..10].copy_from_slice(&(entries.len() as u16).to_le_bytes());
    output[10..12].fill(0);
    let mut offset = HEADER_LEN;
    for entry in entries {
        output[offset..offset + 2].copy_from_slice(&(entry.key.len() as u16).to_le_bytes());
        output[offset + 2..offset + 4].copy_from_slice(&(entry.value.len() as u16).to_le_bytes());
        offset += 4;
        output[offset..offset + entry.key.len()].copy_from_slice(entry.key);
        offset += entry.key.len();
        output[offset..offset + entry.value.len()].copy_from_slice(entry.value);
        offset += entry.value.len();
    }
    Ok(size)
}

#[derive(Clone, Copy, Debug)]
pub struct Environment<'a> {
    bytes: &'a [u8],
    count: usize,
}
impl<'a> Environment<'a> {
    pub fn decode(bytes: &'a [u8]) -> Result<Self, Error> {
        if bytes.len() < HEADER_LEN
            || bytes.len() > MAX_BYTES
            || bytes[..8] != *MAGIC
            || bytes[10..12] != [0, 0]
        {
            return Err(Error::Invalid);
        }
        let count = u16::from_le_bytes([bytes[8], bytes[9]]) as usize;
        if count > MAX_ENTRIES {
            return Err(Error::TooLarge);
        }
        let env = Self {
            bytes,
            count,
        };
        let mut entries = env.entries();
        for index in 0..count {
            let entry = entries.next().ok_or(Error::Invalid)?;
            if !valid(entry) {
                return Err(Error::Invalid);
            }
            if env.entries().take(index).any(|previous| previous.key == entry.key) {
                return Err(Error::Duplicate);
            }
        }
        if entries.offset != bytes.len() {
            return Err(Error::Invalid);
        }
        Ok(env)
    }

    pub const fn len(self) -> usize {
        self.count
    }

    pub const fn is_empty(self) -> bool {
        self.count == 0
    }

    pub fn entries(self) -> Entries<'a> {
        Entries {
            bytes: self.bytes,
            offset: HEADER_LEN,
            remaining: self.count,
        }
    }
}

pub struct Entries<'a> {
    bytes: &'a [u8],
    offset: usize,
    remaining: usize,
}
impl<'a> Iterator for Entries<'a> {
    type Item = Entry<'a>;

    fn next(&mut self) -> Option<Self::Item> {
        if self.remaining == 0 {
            return None;
        }
        let sizes = self.bytes.get(self.offset..self.offset.checked_add(4)?)?;
        let key_len = u16::from_le_bytes([sizes[0], sizes[1]]) as usize;
        let value_len = u16::from_le_bytes([sizes[2], sizes[3]]) as usize;
        let start = self.offset.checked_add(4)?;
        let split = start.checked_add(key_len)?;
        let end = split.checked_add(value_len)?;
        let entry = Entry {
            key: self.bytes.get(start..split)?,
            value: self.bytes.get(split..end)?,
        };
        self.offset = end;
        self.remaining -= 1;
        Some(entry)
    }
}
