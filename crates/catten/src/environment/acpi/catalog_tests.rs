use std::{
    alloc::{
        GlobalAlloc,
        Layout,
        System,
    },
    cell::Cell,
    collections::BTreeMap,
};

use super::*;

thread_local! {
    static TRACK: Cell<bool> = const { Cell::new(false) };
    static ALLOCATIONS: Cell<usize> = const { Cell::new(0) };
}
struct Tracer;
#[global_allocator]
static ALLOCATOR: Tracer = Tracer;
unsafe impl GlobalAlloc for Tracer {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        if TRACK.try_with(Cell::get).unwrap_or(false) {
            let _ = ALLOCATIONS.try_with(|count| count.set(count.get() + 1));
        }
        unsafe { System.alloc(layout) }
    }

    unsafe fn dealloc(&self, pointer: *mut u8, layout: Layout) {
        unsafe { System.dealloc(pointer, layout) }
    }
}

#[test]
fn backing_capture_table_copy_and_runtime_lookup_allocate_no_heap() {
    let f = Fixture::new();
    let mut arena = vec![0; ARENA_BYTES];
    let mut regions = [Region::default(); 4];
    ALLOCATIONS.with(|count| count.set(0));
    TRACK.with(|flag| flag.set(true));
    let backing = Backing::capture(
        &mut regions,
        [Region {
            base: 0x1000,
            length: 0x10000,
            kind: 2,
        }],
        u64::MAX,
    )
    .unwrap();
    let catalog = Catalog::capture(&mut arena, 0x1000, u64::MAX, |address, output| {
        backing.check(address, output.len())?;
        f.read(address, output)
    })
    .unwrap();
    assert_eq!(catalog.singleton(*b"APIC").unwrap().unwrap().len(), 44);
    assert_eq!(catalog.tables(*b"SSDT").count(), 1);
    TRACK.with(|flag| flag.set(false));
    assert_eq!(ALLOCATIONS.with(Cell::get), 0);
}

fn seal(bytes: &mut [u8]) {
    let length = bytes.len() as u32;
    bytes[4..8].copy_from_slice(&length.to_le_bytes());
    bytes[9] = 0;
    bytes[9] = 0u8.wrapping_sub(bytes.iter().fold(0u8, |s, b| s.wrapping_add(*b)));
}
fn table(signature: [u8; 4], size: usize) -> Vec<u8> {
    let mut bytes = vec![0; size];
    bytes[..4].copy_from_slice(&signature);
    bytes[8] = 6;
    seal(&mut bytes);
    bytes
}
struct Fixture {
    source: BTreeMap<u64, Vec<u8>>,
}
impl Fixture {
    fn new() -> Self {
        let mut source = BTreeMap::new();
        let mut rsdp = vec![0; 36];
        rsdp[..8].copy_from_slice(b"RSD PTR ");
        rsdp[15] = 2;
        rsdp[20..24].copy_from_slice(&36u32.to_le_bytes());
        rsdp[24..32].copy_from_slice(&0x2000u64.to_le_bytes());
        rsdp[8] = 0u8.wrapping_sub(rsdp[..20].iter().fold(0u8, |s, b| s.wrapping_add(*b)));
        rsdp[32] = 0u8.wrapping_sub(rsdp.iter().fold(0u8, |s, b| s.wrapping_add(*b)));
        source.insert(0x1000, rsdp);
        let mut fadt = table(*b"FACP", 276);
        fadt[140..148].copy_from_slice(&0x6000u64.to_le_bytes());
        seal(&mut fadt);
        source.insert(0x3000, fadt);
        source.insert(0x4000, table(*b"APIC", 44));
        source.insert(0x5000, table(*b"SSDT", 40));
        source.insert(0x6000, table(*b"DSDT", 40));
        let mut f = Self {
            source,
        };
        f.root(&[0x3000, 0x4000, 0x5000]);
        f
    }

    fn root(&mut self, addresses: &[u64]) {
        let mut xsdt = table(*b"XSDT", 36);
        for address in addresses {
            xsdt.extend_from_slice(&address.to_le_bytes());
        }
        seal(&mut xsdt);
        self.source.insert(0x2000, xsdt);
    }

    fn read(&self, address: u64, output: &mut [u8]) -> Result<(), Error> {
        let bytes = self.source.get(&address).ok_or(Error::Backing)?;
        output.copy_from_slice(bytes.get(..output.len()).ok_or(Error::Backing)?);
        Ok(())
    }

    fn capture<'a>(&self, arena: &'a mut [u8]) -> Result<Catalog<'a>, Error> {
        Catalog::capture(arena, 0x1000, u64::MAX, |address, output| self.read(address, output))
    }
}

#[test]
fn copied_catalog_includes_linked_dsdt_and_preserves_ssdt_order() {
    let mut f = Fixture::new();
    f.source.insert(0x7000, table(*b"SSDT", 48));
    f.root(&[0x3000, 0x5000, 0x4000, 0x7000]);
    let mut arena = vec![0; 4096];
    let catalog = f.capture(&mut arena).unwrap();
    assert_eq!(catalog.count(), 6);
    assert_eq!(catalog.tables(*b"SSDT").map(|t| t.source).collect::<Vec<_>>(), [0x5000, 0x7000]);
    let original = catalog.singleton(*b"APIC").unwrap().unwrap().to_vec();
    f.source.clear(); // returned bytes have no firmware/source lifetime dependency
    assert_eq!(catalog.singleton(*b"APIC").unwrap().unwrap(), original);
    assert_eq!(catalog.singleton(*b"DSDT").unwrap().unwrap().len(), 40);
    assert_eq!(catalog.singleton(*b"TPM2"), Ok(None));
    assert!(catalog.bytes_used() < 4096);
}

#[test]
fn no_valid_prefix_survives_late_error_duplicate_or_overlap() {
    let mut arena = vec![0; 4096];
    let mut f = Fixture::new();
    f.source.get_mut(&0x5000).unwrap()[9] ^= 1;
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Table));
    let mut f = Fixture::new();
    f.root(&[0x3000, 0x4000, 0x4000]);
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Overlap));
    let mut f = Fixture::new();
    f.source.insert(0x3010, table(*b"SSDT", 40));
    f.root(&[0x3000, 0x3010]);
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Overlap));
    let mut f = Fixture::new();
    let duplicate = f.source[&0x3000].clone();
    f.source.insert(0x7000, duplicate);
    f.root(&[0x3000, 0x7000]);
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Duplicate));
    let mut f = Fixture::new();
    f.source.insert(0x7000, table(*b"APIC", 44));
    f.root(&[0x3000, 0x4000, 0x7000]);
    let catalog = f.capture(&mut arena).unwrap();
    assert_eq!(catalog.singleton(*b"APIC"), Err(Error::Duplicate));
}

#[test]
fn linked_dsdt_requires_supported_fadt_unambiguous_pointer_and_identity() {
    let mut arena = vec![0; 4096];
    let mut f = Fixture::new();
    f.root(&[0x4000]);
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Missing));
    let mut f = Fixture::new();
    let fadt = f.source.get_mut(&0x3000).unwrap();
    fadt[40..44].copy_from_slice(&0x7000u32.to_le_bytes());
    seal(fadt);
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Duplicate));
    let mut f = Fixture::new();
    f.source.insert(0x6000, table(*b"SSDT", 40));
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Table));
    let mut f = Fixture::new();
    let fadt = f.source.get_mut(&0x3000).unwrap();
    fadt[8] = 1;
    seal(fadt);
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Unsupported));
    let mut f = Fixture::new();
    f.root(&[0x3000, 0x6000]);
    assert!(f.capture(&mut arena).is_ok());
}

#[test]
fn capture_rejects_bad_extent_capacity_and_header_change_before_publication() {
    let f = Fixture::new();
    let mut arena = vec![0; 128];
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Capacity));
    let mut arena = vec![0; 4096];
    let result = Catalog::capture(&mut arena, 0x1000, u64::MAX, |address, output| {
        f.read(address, output)?;
        if address == 0x3000 && output.len() > 36 {
            output[8] ^= 1;
            seal(output);
        }
        Ok(())
    });
    assert_eq!(result.err(), Some(Error::Table));
    let mut f = Fixture::new();
    let bad = f.source.get_mut(&0x4000).unwrap();
    bad[4..8].copy_from_slice(&65537u32.to_le_bytes());
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Table));
    assert_eq!(
        Catalog::capture(&mut arena, 0, u64::MAX, |_, _| panic!("invalid root read")).err(),
        Some(Error::Address)
    );
}

#[test]
fn aggregate_budget_directory_limit_and_copy_failure_publish_nothing() {
    let mut f = Fixture::new();
    let mut addresses = vec![0x3000];
    // Nonoverlapping maximum-sized SDTs exceed the aggregate budget even when
    // the caller offers a larger arena. No partial catalog is returned.
    for index in 0..16u64 {
        let address = 0x10000 + index * 0x10000;
        f.source.insert(address, table(*b"SSDT", 65536));
        addresses.push(address);
    }
    f.root(&addresses);
    let mut arena = vec![0; ARENA_BYTES + 65536];
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Capacity));

    // 256 root entries plus XSDT and the linked DSDT fit the fixed metadata.
    let mut f = Fixture::new();
    let mut addresses = vec![0x3000];
    for index in 0..255u64 {
        let address = 0x10000 + index * 0x100;
        f.source.insert(address, table(*b"SSDT", 36));
        addresses.push(address);
    }
    f.root(&addresses);
    assert_eq!(f.capture(&mut arena).unwrap().count(), 258);
    addresses.push(0x4000);
    f.root(&addresses);
    assert_eq!(f.capture(&mut arena).err(), Some(Error::Root));

    let f = Fixture::new();
    assert_eq!(
        Catalog::capture(&mut arena, 0x1000, u64::MAX, |address, output| {
            if address == 0x5000 && output.len() > 36 {
                output[0] = 0xff; // simulate a failed copy after partial output
                return Err(Error::Backing);
            }
            f.read(address, output)
        })
        .err(),
        Some(Error::Backing)
    );
}

#[test]
fn every_firmware_read_is_confined_to_captured_backing() {
    let regions = [
        Region {
            base: 0x1000,
            length: 0x5000,
            kind: 2,
        },
        Region {
            base: 0x6000,
            length: 0x1000,
            kind: 8,
        },
    ];
    let mut storage = [Region::default(); 4];
    let backing = Backing::capture(&mut storage, regions, u64::MAX).unwrap();
    let f = Fixture::new();
    let mut arena = vec![0; 4096];
    let mut reads = 0;
    let catalog = Catalog::capture(&mut arena, 0x1000, u64::MAX, |address, output| {
        backing.check(address, output.len())?;
        reads += 1;
        f.read(address, output)
    })
    .unwrap();
    assert_eq!(catalog.count(), 5);
    assert!(reads > 5);
    assert_eq!(backing.check(0x5ff0, 64), Ok(())); // adjacent allowed classes cover the whole span
    assert_eq!(backing.check(0x6fff, 2), Err(Error::Backing));
}

#[test]
fn backing_rejects_holes_forbidden_overlap_overflow_and_region_capacity() {
    let mut storage = [Region::default(); 4];
    for kind in [0, 1, 4, 5, 6, 7, 9, u64::MAX] {
        let map = [
            Region {
                base: 0x1000,
                length: 0x2000,
                kind: 2,
            },
            Region {
                base: 0x1800,
                length: 0x100,
                kind,
            },
        ];
        let backing = Backing::capture(&mut storage, map, u64::MAX).unwrap();
        assert_eq!(backing.check(0x1700, 0x200), Err(Error::Backing));
    }
    let backing = Backing::capture(
        &mut storage,
        [
            Region {
                base: 0x1000,
                length: 0x100,
                kind: 3,
            },
            Region {
                base: 0x1200,
                length: 0x100,
                kind: 8,
            },
        ],
        u64::MAX,
    )
    .unwrap();
    assert_eq!(backing.check(0x1000, 0x300), Err(Error::Backing));
    for region in [
        Region {
            base: 0,
            length: 0,
            kind: 2,
        },
        Region {
            base: u64::MAX,
            length: 2,
            kind: 2,
        },
        Region {
            base: 1 << 48,
            length: 1,
            kind: 2,
        },
    ] {
        assert!(Backing::capture(&mut storage, [region], (1 << 48) - 1).is_err());
    }
    assert_eq!(Backing::capture(&mut storage, [], u64::MAX).err(), Some(Error::Backing));
    assert_eq!(
        Backing::capture(
            &mut storage,
            [Region {
                base: 0x1000,
                length: 0x1000,
                kind: 2
            }; 5],
            u64::MAX
        )
        .err(),
        Some(Error::Capacity)
    );
}
