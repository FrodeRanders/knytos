//! Bounded firmware filesystem reads shared by guard and consuming fixture.
use alloc::vec::Vec;

use uefi::{
    CStr16,
    Status,
    proto::media::file::{
        Directory,
        File,
        FileAttribute,
        FileInfo,
        FileMode,
    },
};
#[repr(align(8))]
struct Info([u8; 1024]);
pub fn read(root: &mut Directory, path: &CStr16, limit: usize) -> Result<Vec<u8>, Status> {
    let handle = root.open(path, FileMode::Read, FileAttribute::empty()).map_err(|e| e.status())?;
    let mut file = handle.into_regular_file().ok_or(Status::BAD_BUFFER_SIZE)?;
    let mut info = Info([0; 1024]);
    let size = file.get_info::<FileInfo>(&mut info.0).map_err(|e| e.status())?.file_size();
    let size = usize::try_from(size).map_err(|_| Status::BAD_BUFFER_SIZE)?;
    if size == 0 || size > limit {
        return Err(Status::BAD_BUFFER_SIZE);
    }
    let mut bytes = Vec::new();
    bytes.try_reserve_exact(size).map_err(|_| Status::OUT_OF_RESOURCES)?;
    bytes.resize(size, 0);
    let mut offset = 0;
    while offset < size {
        let count = file.read(&mut bytes[offset..]).map_err(|e| e.status())?;
        if count == 0 || count > size - offset {
            return Err(Status::BAD_BUFFER_SIZE);
        }
        offset += count;
    }
    let mut extra = [0; 1];
    if file.read(&mut extra).map_err(|e| e.status())? != 0 {
        return Err(Status::BAD_BUFFER_SIZE);
    }
    Ok(bytes)
}
