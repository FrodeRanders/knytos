use super::*;

fn seal(bytes: &mut [u8]) {
    let length = bytes.len() as u32;
    bytes[4..8].copy_from_slice(&length.to_le_bytes());
    bytes[9] = 0;
    bytes[9] = 0u8.wrapping_sub(bytes.iter().fold(0u8, |sum, byte| sum.wrapping_add(*byte)));
}

struct Fixture {
    rsdp: [u8; 36],
    xsdt: Vec<u8>,
    tables: Vec<Vec<u8>>,
}

impl Fixture {
    fn new(signatures: &[[u8; 4]]) -> Self {
        let mut rsdp = [0; 36];
        rsdp[..8].copy_from_slice(b"RSD PTR ");
        rsdp[15] = 2;
        rsdp[20..24].copy_from_slice(&36u32.to_le_bytes());
        rsdp[24..32].copy_from_slice(&0x1000u64.to_le_bytes());
        let mut xsdt = vec![0; 36];
        xsdt[..4].copy_from_slice(b"XSDT");
        let mut tables = Vec::new();
        for (index, signature) in signatures.iter().enumerate() {
            let mut table = vec![0; 80];
            table[..4].copy_from_slice(signature);
            seal(&mut table);
            tables.push(table);
            xsdt.extend_from_slice(&(0x2000 + index as u64 * 0x1000).to_le_bytes());
        }
        seal(&mut xsdt);
        let mut fixture = Self {
            rsdp,
            xsdt,
            tables,
        };
        fixture.seal_rsdp();
        fixture
    }

    fn seal_rsdp(&mut self) {
        self.rsdp[8] = 0;
        self.rsdp[8] =
            0u8.wrapping_sub(self.rsdp[..20].iter().fold(0u8, |s, b| s.wrapping_add(*b)));
        self.rsdp[32] = 0;
        self.rsdp[32] = 0u8.wrapping_sub(self.rsdp.iter().fold(0u8, |s, b| s.wrapping_add(*b)));
    }

    fn lookup(&self, mask: u64) -> Result<Option<&[u8]>, Error> {
        singleton(&self.rsdp, *b"SPCR", mask, |address| {
            if address == 0x1000 {
                return Ok(&self.xsdt);
            }
            let index = address
                .checked_sub(0x2000)
                .filter(|n| n.is_multiple_of(0x1000))
                .ok_or(Error::Address)?
                / 0x1000;
            self.tables.get(index as usize).map(Vec::as_slice).ok_or(Error::Address)
        })
    }
}

#[test]
fn singleton_complete_directory_missing_duplicate_and_late_error() {
    let f = Fixture::new(&[*b"FACP", *b"SPCR", *b"GTDT"]);
    assert_eq!(f.lookup(u64::MAX).unwrap(), Some(f.tables[1].as_slice()));
    assert_eq!(Fixture::new(&[*b"FACP"]).lookup(u64::MAX), Ok(None));
    assert_eq!(Fixture::new(&[*b"SPCR", *b"SPCR"]).lookup(u64::MAX), Err(Error::Duplicate));
    let mut f = f;
    f.tables[2][9] ^= 1;
    assert_eq!(f.lookup(u64::MAX), Err(Error::Table));
}

#[test]
fn root_identity_both_checksums_lengths_and_capacity_reject() {
    for offset in [0, 8, 15, 20, 32] {
        let mut f = Fixture::new(&[*b"SPCR"]);
        f.rsdp[offset] ^= 1;
        assert!(f.lookup(u64::MAX).is_err());
    }
    let mut f = Fixture::new(&[*b"SPCR"]);
    f.rsdp[8] ^= 1;
    f.rsdp[32] ^= 1; // extended sum valid, legacy sum bad
    assert!(checksum(&f.rsdp));
    assert_eq!(f.lookup(u64::MAX), Err(Error::Root));
    for offset in [0, 4, 9] {
        let mut f = Fixture::new(&[*b"SPCR"]);
        f.xsdt[offset] ^= 1;
        assert!(f.lookup(u64::MAX).is_err());
    }
    let mut f = Fixture::new(&[*b"SPCR"]);
    f.xsdt.push(0);
    seal(&mut f.xsdt);
    assert_eq!(f.lookup(u64::MAX), Err(Error::Root));
    let mut f = Fixture::new(&[*b"SPCR"]);
    for _ in 0..MAX_ROOT_TABLES {
        f.xsdt.extend_from_slice(&0x2000u64.to_le_bytes());
    }
    seal(&mut f.xsdt);
    assert_eq!(f.lookup(u64::MAX), Err(Error::Root));
    for length in 0..36 {
        assert!(
            singleton(&f.rsdp[..length], *b"SPCR", u64::MAX, |_| panic!("short root read"))
                .is_err()
        );
    }
}

#[test]
fn physical_bounds_reject_before_reads_or_selection() {
    for address in [0, u64::MAX - 15, 1 << 48] {
        let mut f = Fixture::new(&[*b"SPCR"]);
        f.rsdp[24..32].copy_from_slice(&address.to_le_bytes());
        f.seal_rsdp();
        assert_eq!(
            singleton(&f.rsdp, *b"SPCR", (1 << 48) - 1, |_| panic!("bad address read")),
            Err(Error::Address)
        );
    }
    let mut f = Fixture::new(&[*b"SPCR"]);
    f.xsdt[36..44].copy_from_slice(&0u64.to_le_bytes());
    seal(&mut f.xsdt);
    assert_eq!(f.lookup(u64::MAX), Err(Error::Address));
    let f = Fixture::new(&[*b"SPCR"]);
    assert_eq!(f.lookup(0x200f), Err(Error::Address));
    assert_eq!(physical_span(u64::MAX, 1, u64::MAX), Err(Error::Address));
}

#[test]
fn complete_sdt_bounds_never_accept_a_prefix() {
    let f = Fixture::new(&[*b"SPCR"]);
    for length in 0..80 {
        assert_eq!(table(&f.tables[0][..length]), Err(Error::Table));
    }
    let mut trailing = f.tables[0].clone();
    trailing.push(0);
    assert_eq!(table(&trailing), Err(Error::Table));
    assert_eq!(table(&vec![0; MAX_TABLE + 1]), Err(Error::Table));
}
