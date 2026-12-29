//! Allocation-free, bounded, immutable ACPI snapshot. Firmware memory is never
//! returned to consumers; the caller owns the destination arena for its lifetime.

use super::sdt::early::{
    self,
    Error,
};

pub const MAX_REGIONS: usize = 1024;
pub const ARENA_BYTES: usize = 1024 * 1024;
const MAX_TABLES: usize = early::MAX_ROOT_TABLES + 2; // XSDT + optional linked DSDT

#[derive(Clone, Copy, Default, Debug)]
pub struct Region {
    pub base: u64,
    pub length: u64,
    pub kind: u64,
}

pub struct Backing<'a> {
    regions: &'a [Region],
    mask: u64,
}

impl<'a> Backing<'a> {
    /// Capture trusted boot-map metadata once. Types are Limine protocol values,
    /// never a caller's device name/classification. No heap-backed copy is used.
    pub fn capture(
        storage: &'a mut [Region],
        regions: impl IntoIterator<Item = Region>,
        mask: u64,
    ) -> Result<Self, Error> {
        let mut count = 0;
        for region in regions {
            if count == storage.len() || count == MAX_REGIONS {
                return Err(Error::Capacity);
            }
            if region.length == 0
                || region.base.checked_add(region.length).is_none()
                || region.base & !mask != 0
                || (region.base + region.length - 1) & !mask != 0
            {
                return Err(Error::Backing);
            }
            storage[count] = region;
            count += 1;
        }
        if count == 0 {
            return Err(Error::Backing);
        }
        Ok(Self {
            regions: &storage[..count],
            mask,
        })
    }

    pub fn check(&self, address: u64, length: usize) -> Result<(), Error> {
        early::physical_span(address, length, self.mask)?;
        let end = address + length as u64;
        // ACPI reclaimable, ACPI NVS, mapped reserved: mapped and excluded from
        // the usable-frame allocator by the required Limine revision contract.
        for region in self.regions {
            if !matches!(region.kind, 2 | 3 | 8)
                && region.base < end
                && address < region.base + region.length
            {
                return Err(Error::Backing);
            }
        }
        let mut cursor = address;
        while cursor < end {
            let mut covered = cursor;
            for region in self.regions {
                if matches!(region.kind, 2 | 3 | 8)
                    && region.base <= cursor
                    && cursor < region.base + region.length
                {
                    covered = covered.max(region.base + region.length);
                }
            }
            if covered == cursor {
                return Err(Error::Backing);
            }
            cursor = covered.min(end);
        }
        Ok(())
    }
}

#[derive(Clone, Copy, Default)]
struct Entry {
    source: u64,
    offset: usize,
    length: usize,
    signature: [u8; 4],
}

pub struct Catalog<'a> {
    arena: &'a [u8],
    entries: [Entry; MAX_TABLES],
    count: usize,
}

#[derive(Clone, Copy)]
pub struct Table<'a> {
    pub source: u64,
    pub signature: [u8; 4],
    pub bytes: &'a [u8],
}

struct Capture<'a, R> {
    arena: &'a mut [u8],
    used: usize,
    entries: [Entry; MAX_TABLES],
    count: usize,
    rsdp: u64,
    mask: u64,
    read: R,
}

impl<R: FnMut(u64, &mut [u8]) -> Result<(), Error>> Capture<'_, R> {
    fn append(&mut self, source: u64) -> Result<usize, Error> {
        early::physical_span(source, 36, self.mask)?;
        let mut header = [0; 36];
        (self.read)(source, &mut header)?;
        let length = u32::from_le_bytes(header[4..8].try_into().unwrap()) as usize;
        if !(36..=early::MAX_TABLE).contains(&length) {
            return Err(Error::Table);
        }
        early::physical_span(source, length, self.mask)?;
        if source < self.rsdp + 36 && self.rsdp < source + length as u64 {
            return Err(Error::Overlap);
        }
        for entry in &self.entries[..self.count] {
            if source < entry.source + entry.length as u64 && entry.source < source + length as u64
            {
                return Err(Error::Overlap);
            }
        }
        if self.count == MAX_TABLES {
            return Err(Error::Capacity);
        }
        let offset = self.used.checked_add(7).ok_or(Error::Capacity)? & !7;
        let end = offset
            .checked_add(length)
            .filter(|end| *end <= self.arena.len().min(ARENA_BYTES))
            .ok_or(Error::Capacity)?;
        (self.read)(source, &mut self.arena[offset..end])?;
        early::table(&self.arena[offset..end])?;
        if self.arena[offset..offset + 36] != header {
            return Err(Error::Table);
        }
        let index = self.count;
        self.entries[index] = Entry {
            source,
            offset,
            length,
            signature: header[..4].try_into().unwrap(),
        };
        self.count += 1;
        self.used = end;
        Ok(index)
    }

    fn bytes(&self, index: usize) -> &[u8] {
        let entry = self.entries[index];
        &self.arena[entry.offset..entry.offset + entry.length]
    }
}

impl<'a> Catalog<'a> {
    /// `read` copies exactly the requested span after checking actual backing.
    /// Errors never return a prefix catalog. The caller must not retry capture
    /// into a published arena. All source and arena spans must be disjoint.
    pub fn capture(
        arena: &'a mut [u8],
        rsdp: u64,
        mask: u64,
        mut read: impl FnMut(u64, &mut [u8]) -> Result<(), Error>,
    ) -> Result<Self, Error> {
        early::physical_span(rsdp, 36, mask)?;
        let mut root = [0; 36];
        read(rsdp, &mut root)?;
        let xsdt = early::xsdt_address(&root)?;
        let mut capture = Capture {
            arena,
            used: 0,
            entries: [Entry::default(); MAX_TABLES],
            count: 0,
            rsdp,
            mask,
            read,
        };
        let root_index = capture.append(xsdt)?;
        let count = early::xsdt_entries(capture.bytes(root_index))?.len();
        for index in 0..count {
            let start = 36 + index * 8;
            let address =
                u64::from_le_bytes(capture.bytes(root_index)[start..start + 8].try_into().unwrap());
            capture.append(address)?;
        }
        // DSDT is reached through the unique FADT rather than normally through
        // XSDT. Preserve SSDT directory order; never load firmware code here.
        let mut fadt = None;
        for (index, entry) in capture.entries[..capture.count].iter().enumerate() {
            if entry.signature == *b"FACP" && fadt.replace(index).is_some() {
                return Err(Error::Duplicate);
            }
        }
        let fadt = capture.bytes(fadt.ok_or(Error::Missing)?);
        if fadt.len() < 148 || !(3..=6).contains(&fadt[8]) {
            return Err(Error::Unsupported);
        }
        let legacy = u64::from(u32::from_le_bytes(fadt[40..44].try_into().unwrap()));
        let extended = u64::from_le_bytes(fadt[140..148].try_into().unwrap());
        if legacy != 0 && extended != 0 && legacy != extended {
            return Err(Error::Duplicate);
        }
        let dsdt = if extended != 0 {
            extended
        } else {
            legacy
        };
        let existing =
            capture.entries[..capture.count].iter().position(|entry| entry.source == dsdt);
        let index = match existing {
            Some(index) => index,
            None => capture.append(dsdt)?,
        };
        if capture.entries[index].signature != *b"DSDT" {
            return Err(Error::Table);
        }
        if capture.entries[..capture.count]
            .iter()
            .filter(|entry| entry.signature == *b"DSDT")
            .count()
            != 1
        {
            return Err(Error::Duplicate);
        }
        Ok(Self {
            arena: &capture.arena[..capture.used],
            entries: capture.entries,
            count: capture.count,
        })
    }

    pub fn iter(&self) -> impl Iterator<Item = Table<'_>> {
        self.entries[..self.count].iter().map(|entry| Table {
            source: entry.source,
            signature: entry.signature,
            bytes: &self.arena[entry.offset..entry.offset + entry.length],
        })
    }

    pub fn tables(&self, signature: [u8; 4]) -> impl Iterator<Item = Table<'_>> {
        self.iter().filter(move |table| table.signature == signature)
    }

    pub fn singleton(&self, signature: [u8; 4]) -> Result<Option<&[u8]>, Error> {
        let mut tables = self.tables(signature);
        let selected = tables.next().map(|table| table.bytes);
        if tables.next().is_some() {
            return Err(Error::Duplicate);
        }
        Ok(selected)
    }

    pub fn bytes_used(&self) -> usize {
        self.arena.len()
    }

    pub fn count(&self) -> usize {
        self.count
    }
}

#[cfg(test)]
#[path = "catalog_tests.rs"]
mod tests;
