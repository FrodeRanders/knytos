//! File-only fixture input, with one bounded erasing private-key owner.
use std::{
    fs::File,
    io::{
        self,
        Read,
    },
    path::Path,
};

use zeroize::Zeroizing;

pub fn read(path: &Path) -> io::Result<Zeroizing<[u8; 32]>> {
    let mut file = File::open(path)?;
    let mut key = Zeroizing::new([0; 32]);
    file.read_exact(&mut *key)?;
    let mut extra = Zeroizing::new([0; 1]);
    if file.read(&mut *extra)? != 0 {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "recipient key must contain exactly 32 bytes",
        ));
    }
    Ok(key)
}
