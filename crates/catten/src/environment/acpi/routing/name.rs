use super::{
    ErrorKind,
    MAX_NAME_BYTES,
    MAX_PARENT_PREFIXES,
};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Prefix {
    Absolute,
    Relative {
        parents: u8,
    },
}

/// Canonical external engine path: four-byte NameSegs separated by dots.
/// This is not a raw AML NameString and never a resolved namespace identity.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct NamePath {
    bytes: [u8; MAX_NAME_BYTES],
    len: u8,
    prefix: Prefix,
    segments: u8,
}

impl NamePath {
    pub fn as_bytes(&self) -> &[u8] {
        &self.bytes[..usize::from(self.len)]
    }

    pub fn prefix(&self) -> Prefix {
        self.prefix
    }

    pub(super) fn segment_count(&self) -> u8 {
        self.segments
    }

    pub(super) fn parse(bytes: &[u8], allow_root: bool) -> Result<Self, ErrorKind> {
        if bytes.len() > MAX_NAME_BYTES {
            return Err(ErrorKind::Capacity);
        }
        let Some((&0, text)) = bytes.split_last() else {
            return Err(ErrorKind::NamePath);
        };
        let (prefix, text) = if text.first() == Some(&b'\\') {
            (Prefix::Absolute, &text[1..])
        } else {
            let parents = text.iter().take_while(|&&byte| byte == b'^').count();
            if parents > MAX_PARENT_PREFIXES {
                return Err(ErrorKind::Capacity);
            }
            (
                Prefix::Relative {
                    parents: parents as u8,
                },
                &text[parents..],
            )
        };
        let mut segments = 0;
        if text.is_empty() {
            if !allow_root || prefix != Prefix::Absolute {
                return Err(ErrorKind::NamePath);
            }
        } else {
            for segment in text.split(|&byte| byte == b'.') {
                if segment.len() != 4
                    || !(segment[0].is_ascii_uppercase() || segment[0] == b'_')
                    || segment
                        .iter()
                        .skip(1)
                        .any(|&b| !(b.is_ascii_uppercase() || b.is_ascii_digit() || b == b'_'))
                {
                    return Err(ErrorKind::NamePath);
                }
                segments += 1;
            }
        }
        let mut result = Self {
            bytes: [0; MAX_NAME_BYTES],
            len: bytes.len() as u8,
            prefix,
            segments,
        };
        result.bytes[..bytes.len()].copy_from_slice(bytes);
        Ok(result)
    }
}
