use knytos_launch::trust::installation::tpm2::fifo::{
    FifoError,
    fdt::locality_zero,
};
struct Tree {
    structure: Vec<u8>,
    strings: Vec<u8>,
}
impl Tree {
    fn word(&mut self, v: u32) {
        self.structure.extend_from_slice(&v.to_be_bytes());
    }

    fn node(&mut self, name: &str) {
        self.word(1);
        self.structure.extend_from_slice(name.as_bytes());
        self.structure.push(0);
        while !self.structure.len().is_multiple_of(4) {
            self.structure.push(0);
        }
    }

    fn end(&mut self) {
        self.word(2);
    }

    fn prop(&mut self, name: &str, value: &[u8]) {
        let key = self.strings.len();
        self.strings.extend_from_slice(name.as_bytes());
        self.strings.push(0);
        self.word(3);
        self.word(value.len() as u32);
        self.word(key as u32);
        self.structure.extend_from_slice(value);
        while !self.structure.len().is_multiple_of(4) {
            self.structure.push(0);
        }
    }

    fn tpm(&mut self, disabled: bool, duplicate: bool, size: u64) {
        self.node("tpm@c000000");
        self.prop("compatible", b"tcg,tpm-tis-mmio\0");
        let mut reg = 0xc00_0000u64.to_be_bytes().to_vec();
        reg.extend_from_slice(&size.to_be_bytes());
        self.prop("reg", &reg);
        if duplicate {
            self.prop("reg", &reg);
        }
        if disabled {
            self.prop("status", b"disabled\0");
        }
        self.end();
    }

    fn finish(mut self) -> Vec<u8> {
        self.end();
        self.word(9);
        let ss = 56;
        let names = ss + self.structure.len();
        let total = names + self.strings.len();
        let mut b = vec![0; 56];
        for (o, v) in [
            (0, 0xd00dfeed),
            (4, total as u32),
            (8, ss as u32),
            (12, names as u32),
            (16, 40),
            (20, 17),
            (24, 16),
            (32, self.strings.len() as u32),
            (36, self.structure.len() as u32),
        ] {
            b[o..o + 4].copy_from_slice(&v.to_be_bytes());
        }
        b.extend_from_slice(&self.structure);
        b.extend_from_slice(&self.strings);
        b
    }
}
fn root() -> Tree {
    let mut t = Tree {
        structure: vec![],
        strings: vec![],
    };
    t.node("");
    t.prop("#address-cells", &2u32.to_be_bytes());
    t.prop("#size-cells", &2u32.to_be_bytes());
    t
}
fn good() -> Vec<u8> {
    let mut t = root();
    t.tpm(false, false, 0x5000);
    t.finish()
}
fn translated(variant: usize) -> Vec<u8> {
    let mut t = root();
    t.node("platform-bus");
    t.prop("compatible", b"qemu,platform\0simple-bus\0");
    t.prop("#address-cells", &1u32.to_be_bytes());
    t.prop("#size-cells", &1u32.to_be_bytes());
    let mut ranges = 0u32.to_be_bytes().to_vec();
    ranges.extend_from_slice(
        &(if variant == 3 {
            u64::MAX - 4095
        } else {
            0xc00_0000u64
        })
        .to_be_bytes(),
    );
    ranges.extend_from_slice(
        &(if variant == 1 {
            4096u32
        } else {
            0x2000000u32
        })
        .to_be_bytes(),
    );
    if variant == 2 {
        let extra = ranges.clone();
        ranges.extend_from_slice(&extra);
    }
    t.prop("ranges", &ranges);
    if variant == 4 {
        t.prop("status", b"disabled\0");
    }
    t.node("tpm");
    t.prop("compatible", b"tcg,tpm-tis-mmio\0");
    let mut reg = 0u32.to_be_bytes().to_vec();
    reg.extend_from_slice(&0x5000u32.to_be_bytes());
    t.prop("reg", &reg);
    t.end();
    t.end();
    t.finish()
}
#[test]
fn one_enabled_simple_bus_translation_requires_full_window_containment() {
    assert_eq!(locality_zero(&translated(0), u64::MAX), Ok(0xc00_0000));
    for variant in 1..5 {
        assert_eq!(locality_zero(&translated(variant), u64::MAX), Err(FifoError::Profile));
    }
    assert!(locality_zero(&translated(0), 0xc00_4fff).is_err());
}
#[test]
fn one_root_device_with_complete_contained_range_and_exact_tree() {
    let b = good();
    assert_eq!(locality_zero(&b, u64::MAX), Ok(0xc00_0000));
    for n in 0..b.len() {
        assert_eq!(locality_zero(&b[..n], u64::MAX), Err(FifoError::Profile));
    }
    let mut extended = b.clone();
    extended.push(0);
    assert!(locality_zero(&extended, u64::MAX).is_err());
    assert!(locality_zero(&b, 0xc00_4ffe).is_err());
    assert!(locality_zero(&b, 0xc00_4fff).is_ok());
}
#[test]
fn duplicate_disabled_translated_and_wrong_geometry_never_choose_a_fallback() {
    for variant in 0..7 {
        let mut t = root();
        match variant {
            0 => {
                t.tpm(false, false, 0x5000);
                t.tpm(false, false, 0x5000);
            }
            1 => t.tpm(true, false, 0x5000),
            2 => t.tpm(false, true, 0x5000),
            3 => t.tpm(false, false, 0x1000),
            4 => {
                t.node("bus");
                t.prop("ranges", &[]);
                t.tpm(false, false, 0x5000);
                t.end();
            }
            5 => {
                t.prop("#address-cells", &1u32.to_be_bytes());
                t.tpm(false, false, 0x5000);
            }
            _ => {}
        };
        assert_eq!(locality_zero(&t.finish(), u64::MAX), Err(FifoError::Profile));
    }
}
#[test]
fn malformed_layout_reservations_tokens_cells_and_strings_reject_without_panics() {
    let b = good();
    for (o, v) in [
        (0, 0),
        (8, 0),
        (8, u32::MAX),
        (12, 56),
        (16, 56),
        (20, 16),
        (24, 17),
        (32, u32::MAX),
        (36, u32::MAX),
        (56, 3),
    ] {
        let mut bad = b.clone();
        bad[o..o + 4].copy_from_slice(&v.to_be_bytes());
        assert!(locality_zero(&bad, u64::MAX).is_err());
    }
    for o in 40..56 {
        let mut bad = b.clone();
        bad[o] = 1;
        assert!(locality_zero(&bad, u64::MAX).is_err());
    }
    let mut t = root();
    t.node("tpm");
    t.prop("compatible", b"tcg,tpm-tis-mmio");
    t.end();
    assert!(locality_zero(&t.finish(), u64::MAX).is_err());
}
