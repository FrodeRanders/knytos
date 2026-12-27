//! One bounded FAT16 snapshot, constructed only from a fenced boot selection.
//! No disk image is parsed here. Names, geometry and directory count are fixed.
use alloc::vec::Vec;

use knytos_launch::trust::installation::SelectedBoot;

pub const IMAGE_LEN: usize = 128 * 1024 * 1024;
const SECTOR: usize = 512;
const CLUSTER: usize = 4096;
const FAT_SECTORS: usize = 128;
const FAT_LEN: usize = FAT_SECTORS * SECTOR;
const ROOT_START: usize = SECTOR + 2 * FAT_LEN;
const DATA_START: usize = ROOT_START + 512 * 32;
const CLUSTERS: usize = (IMAGE_LEN - DATA_START) / CLUSTER;
const LIMITS: [usize; 6] = [8 * 1024 * 1024, 64 * 1024, 64 * 1024 * 1024, 512, 328, 128 * 1024];
const NAMES: [[u8; 11]; 6] = [
    *b"LOADER  EFI",
    *b"LIMINE~1CNF",
    *b"KERNEL  ELF",
    *b"INSTALL BIN",
    *b"POLICY  BIN",
    *b"MANAGE  BIN",
];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Size,
    Allocation,
}

pub struct BootVolume<'a> {
    bytes: Vec<u8>,
    _selection: &'a SelectedBoot<'a>,
}
impl<'a> BootVolume<'a> {
    pub fn from_selected(selection: &'a SelectedBoot<'a>) -> Result<Self, Error> {
        let inputs = selection.artifacts();
        let record = selection.installation_record();
        let files = [
            inputs.loader,
            inputs.configuration,
            inputs.kernel,
            &record[..],
            &record[48..376],
            inputs.management.unwrap_or(&[]),
        ];
        layout(core::array::from_fn(|i| files[i].len()))?;
        let mut bytes = Vec::new();
        bytes.try_reserve_exact(IMAGE_LEN).map_err(|_| Error::Allocation)?;
        bytes.resize(IMAGE_LEN, 0);
        bytes[..3].copy_from_slice(&[0xeb, 0x3c, 0x90]);
        bytes[3..11].copy_from_slice(b"KNYTOS  ");
        put16(&mut bytes, 11, SECTOR as u16);
        bytes[13] = (CLUSTER / SECTOR) as u8;
        put16(&mut bytes, 14, 1);
        bytes[16] = 2;
        put16(&mut bytes, 17, 512);
        bytes[21] = 0xf8;
        put16(&mut bytes, 22, FAT_SECTORS as u16);
        put16(&mut bytes, 24, 63);
        put16(&mut bytes, 26, 255);
        put32(&mut bytes, 32, (IMAGE_LEN / SECTOR) as u32);
        bytes[36] = 0x80;
        bytes[38] = 0x29;
        put32(&mut bytes, 39, 0x4b4e5954);
        bytes[43..54].copy_from_slice(b"KNYTOSBOOT ");
        bytes[54..62].copy_from_slice(b"FAT16   ");
        bytes[510..512].copy_from_slice(&[0x55, 0xaa]);
        put16(&mut bytes, SECTOR, 0xfff8);
        put16(&mut bytes, SECTOR + 2, 0xffff);
        let mut cluster = 2;
        let mut entry = 0;
        for (i, data) in files.iter().enumerate() {
            if data.is_empty() {
                continue;
            }
            if i == 1 {
                long_configuration_name(
                    &mut bytes[ROOT_START + entry * 32..ROOT_START + (entry + 1) * 32],
                );
                entry += 1;
            }
            let directory = ROOT_START + entry * 32;
            bytes[directory..directory + 11].copy_from_slice(&NAMES[i]);
            // File-level read-only attribute. The trusted firmware RAM disk
            // remains writable at block level; it is not a hardware write fence.
            bytes[directory + 11] = 1;
            put16(&mut bytes, directory + 26, cluster as u16);
            put32(&mut bytes, directory + 28, data.len() as u32);
            let count = data.len().div_ceil(CLUSTER);
            let start = DATA_START + (cluster - 2) * CLUSTER;
            bytes[start..start + data.len()].copy_from_slice(data);
            for n in 0..count {
                put16(
                    &mut bytes,
                    SECTOR + (cluster + n) * 2,
                    if n + 1 == count {
                        0xffff
                    } else {
                        (cluster + n + 1) as u16
                    },
                );
            }
            cluster += count;
            entry += 1;
        }
        bytes.copy_within(SECTOR..SECTOR + FAT_LEN, SECTOR + FAT_LEN);
        Ok(Self {
            bytes,
            _selection: selection,
        })
    }

    pub fn bytes(&self) -> &[u8] {
        &self.bytes
    }

    /// Firmware ABI boundary. The owner must retain this allocation and the
    /// selection fence, and expose no Rust slices while a device uses it.
    pub fn firmware_buffer(&mut self) -> &mut [u8] {
        &mut self.bytes
    }
}
fn layout(lengths: [usize; 6]) -> Result<(), Error> {
    let mut clusters = 0usize;
    for (i, size) in lengths.into_iter().enumerate() {
        if size > LIMITS[i] || (size == 0 && i != 5) {
            return Err(Error::Size);
        }
        clusters = clusters.checked_add(size.div_ceil(CLUSTER)).ok_or(Error::Size)?;
    }
    if clusters > CLUSTERS {
        return Err(Error::Size);
    }
    Ok(())
}
fn long_configuration_name(entry: &mut [u8]) {
    entry.fill(0xff);
    entry[0] = 0x41;
    entry[11] = 0x0f;
    entry[12] = 0;
    entry[13] = NAMES[1].iter().fold(0u8, |sum, b| sum.rotate_right(1).wrapping_add(*b));
    entry[26..28].fill(0);
    let mut name = "limine.conf".encode_utf16().chain(core::iter::once(0));
    for offset in [1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30] {
        put16(entry, offset, name.next().unwrap_or(0xffff));
    }
}
fn put16(bytes: &mut [u8], offset: usize, value: u16) {
    bytes[offset..offset + 2].copy_from_slice(&value.to_le_bytes());
}
fn put32(bytes: &mut [u8], offset: usize, value: u32) {
    bytes[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn snapshot_has_exact_files_chains_and_matching_fat_copies() {
        use knytos_launch::trust::{
            self,
            installation::{
                BootArtifacts,
                CommitOutcome,
                OpenMode,
                ProtectedStore,
                Record,
                Session,
            },
            signed_policy::BootstrapKey,
        };
        struct Store(Option<Record>);
        impl ProtectedStore for Store {
            fn read_resolved(
                &mut self,
            ) -> Result<Option<Record>, knytos_launch::trust::installation::Error> {
                Ok(self.0)
            }

            fn compare_exchange(
                &mut self,
                old: Option<&Record>,
                replacement: &Record,
            ) -> CommitOutcome {
                assert_eq!(self.0.as_ref(), old);
                self.0 = Some(*replacement);
                CommitOutcome::Confirmed
            }
        }
        let policy = include_bytes!("../../../crates/catten/src/service/admission/test-policy.bin");
        let bootstrap = BootstrapKey::new(crate::BOOTSTRAP).unwrap();
        let cluster = trust::cluster_id(b"boot-trust-tests").unwrap();
        let kernel = alloc::vec![0xa6; CLUSTER * 2 + 37];
        for management in [None, Some(b"sealed fixture".as_slice())] {
            let artifacts = BootArtifacts {
                loader: b"signed loader",
                configuration: b"fixture config",
                kernel: &kernel,
                management,
            };
            let mut store = Store(None);
            let mut session = Session::open(
                &mut store,
                &bootstrap,
                cluster,
                OpenMode::Enrollment {
                    minimum_policy_sequence: 7,
                },
            )
            .unwrap();
            let preparation = session.prepare(policy, &artifacts).unwrap();
            session.commit(preparation).unwrap();
            let selected = session.select(&artifacts).unwrap();
            let volume = BootVolume::from_selected(&selected).unwrap();
            let bytes = volume.bytes();
            assert_eq!(bytes.len(), IMAGE_LEN);
            assert_eq!(&bytes[SECTOR..SECTOR + FAT_LEN], &bytes[SECTOR + FAT_LEN..ROOT_START]);
            assert_eq!(&bytes[510..512], &[0x55, 0xaa]);
            assert_eq!(
                u32::from_le_bytes(bytes[32..36].try_into().unwrap()) as usize * SECTOR,
                IMAGE_LEN
            );
            let expected = [
                artifacts.loader,
                artifacts.configuration,
                artifacts.kernel,
                selected.installation_record().as_slice(),
                policy.as_slice(),
                management.unwrap_or(&[]),
            ];
            let mut file = 0;
            for entry in bytes[ROOT_START..DATA_START].as_chunks::<32>().0 {
                if entry[0] == 0 {
                    break;
                }
                if entry[11] == 0x0f {
                    continue;
                }
                assert_eq!(&entry[..11], &NAMES[file]);
                assert_eq!(entry[11], 1);
                let size = u32::from_le_bytes(entry[28..32].try_into().unwrap()) as usize;
                assert_eq!(size, expected[file].len());
                let mut cluster = u16::from_le_bytes(entry[26..28].try_into().unwrap()) as usize;
                let mut contents = Vec::new();
                let mut seen = 0;
                while cluster < 0xfff8 {
                    assert!((2..2 + CLUSTERS).contains(&cluster));
                    seen += 1;
                    assert!(seen <= size.div_ceil(CLUSTER));
                    let offset = DATA_START + (cluster - 2) * CLUSTER;
                    let count = (size - contents.len()).min(CLUSTER);
                    contents.extend_from_slice(&bytes[offset..offset + count]);
                    cluster = u16::from_le_bytes(
                        bytes[SECTOR + cluster * 2..SECTOR + cluster * 2 + 2].try_into().unwrap(),
                    ) as usize;
                }
                assert_eq!(contents, expected[file]);
                file += 1;
            }
            assert_eq!(
                file,
                if management.is_some() {
                    6
                } else {
                    5
                }
            );
        }
    }

    #[test]
    fn bounds_are_checked_before_image_allocation() {
        assert_eq!(layout(LIMITS), Ok(()));
        for index in 0..LIMITS.len() {
            let mut lengths = LIMITS;
            lengths[index] += 1;
            assert_eq!(layout(lengths), Err(Error::Size));
            lengths[index] = 0;
            assert_eq!(
                layout(lengths),
                if index == 5 {
                    Ok(())
                } else {
                    Err(Error::Size)
                }
            );
        }
        assert_eq!(layout([usize::MAX; 6]), Err(Error::Size));
        const {
            assert!(CLUSTERS > 4085 && CLUSTERS < 65525);
        }
    }
    #[test]
    fn configuration_long_name_has_exact_alias_and_terminator() {
        let mut entry = [0; 32];
        long_configuration_name(&mut entry);
        assert_eq!(&entry[11..14], &[0x0f, 0, 0xfd]);
        let name: Vec<_> = [1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30]
            .map(|i| u16::from_le_bytes(entry[i..i + 2].try_into().unwrap()))
            .into();
        assert_eq!(&name[..11], &"limine.conf".encode_utf16().collect::<Vec<_>>());
        assert_eq!(&name[11..], &[0, 0xffff]);
    }
}
