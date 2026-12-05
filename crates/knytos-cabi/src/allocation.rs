//! Private C heap blocks. The list owns allocations while C borrows their byte
//! pointers. All allocation/deallocation uses Rust's one global allocator.
use alloc::{
    alloc::{
        alloc,
        dealloc,
    },
    boxed::Box,
};
use core::{
    alloc::Layout,
    cmp,
    ptr,
};

use lock_api::Mutex;

#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct AllocationStats {
    pub blocks: u64,
    pub requested_bytes: u64,
    pub peak_requested_bytes: u64,
}

#[repr(C)]
struct Header {
    base: *mut u8,
    layout: Layout,
    size: usize,
    alignment: usize,
    previous: *mut Header,
    next: *mut Header,
}

struct List {
    head: *mut Header,
    aligned: [Option<Box<AlignedAllocation>>; 64],
    stats: AllocationStats,
}

/// Owns the exact Rust allocation while C borrows its bytes. Separate metadata
/// lets the underlying allocator return alignment gaps to its free space.
struct AlignedBytes {
    base: *mut u8,
    layout: Layout,
}

impl Drop for AlignedBytes {
    fn drop(&mut self) {
        // SAFETY: this owner retains the original allocation and exact layout.
        unsafe { dealloc(self.base, self.layout) };
    }
}

struct AlignedAllocation {
    bytes: AlignedBytes,
    size: usize,
    next: Option<Box<AlignedAllocation>>,
}

fn aligned_bucket(user: *mut u8) -> usize {
    // Large alignments have zero low bits. Mix the page and higher address bits.
    let address = user as usize;
    ((address >> 12) ^ (address >> 20) ^ (address >> 28)) & 63
}

fn take_aligned(
    mut link: &mut Option<Box<AlignedAllocation>>,
    user: *mut u8,
) -> Option<Box<AlignedAllocation>> {
    while let Some(node) = link.as_ref() {
        if node.bytes.base == user {
            let mut found = link.take().unwrap();
            *link = found.next.take();
            return Some(found);
        }
        link = &mut link.as_mut().unwrap().next;
    }
    None
}

// SAFETY: the private list and its allocation headers are only accessed while
// its mutex is held. C may access distinct user bytes, not these headers.
unsafe impl Send for List {}

pub(crate) struct Allocations(Mutex<knytos_rt::CountingMutex, List>);

impl Allocations {
    pub const fn new() -> Self {
        Self(Mutex::new(List {
            head: ptr::null_mut(),
            aligned: [const { None }; 64],
            stats: AllocationStats {
                blocks: 0,
                requested_bytes: 0,
                peak_requested_bytes: 0,
            },
        }))
    }

    pub fn allocate(&self, size: usize, alignment: usize) -> *mut u8 {
        let alignment = alignment.max(core::mem::align_of::<Header>());
        if !alignment.is_power_of_two() {
            return ptr::null_mut();
        }
        if alignment > 64 {
            let Ok(layout) = Layout::from_size_align(size.max(1), alignment) else {
                return ptr::null_mut();
            };
            // SAFETY: valid nonzero layout. The local owner releases it if
            // metadata preparation fails before list publication.
            let base = unsafe { alloc(layout) };
            if base.is_null() {
                return base;
            }
            let bytes = AlignedBytes {
                base,
                layout,
            };
            let Ok(mut node) = Box::try_new(AlignedAllocation {
                bytes,
                size,
                next: None,
            }) else {
                return ptr::null_mut();
            };
            let mut list = self.0.lock();
            let bucket = aligned_bucket(base);
            node.next = list.aligned[bucket].take();
            list.aligned[bucket] = Some(node);
            list.stats.blocks += 1;
            list.stats.requested_bytes += size as u64;
            list.stats.peak_requested_bytes =
                cmp::max(list.stats.peak_requested_bytes, list.stats.requested_bytes);
            return base;
        }
        let Some(total) = size
            .max(1)
            .checked_add(core::mem::size_of::<Header>())
            .and_then(|value| value.checked_add(alignment - 1))
        else {
            return ptr::null_mut();
        };
        let Ok(layout) = Layout::from_size_align(total, core::mem::align_of::<Header>()) else {
            return ptr::null_mut();
        };
        // SAFETY: valid nonzero layout; the complete block is installed in the
        // list below before its user bytes cross the C ABI boundary.
        let base = unsafe { alloc(layout) };
        if base.is_null() {
            return base;
        }
        let address =
            (base as usize + core::mem::size_of::<Header>() + alignment - 1) & !(alignment - 1);
        let user = address as *mut u8;
        let header = unsafe { user.sub(core::mem::size_of::<Header>()).cast::<Header>() };
        let mut list = self.0.lock();
        unsafe {
            header.write(Header {
                base,
                layout,
                size,
                alignment,
                previous: ptr::null_mut(),
                next: list.head,
            });
            if !list.head.is_null() {
                (*list.head).previous = header;
            }
        }
        list.head = header;
        list.stats.blocks += 1;
        list.stats.requested_bytes += size as u64;
        list.stats.peak_requested_bytes =
            cmp::max(list.stats.peak_requested_bytes, list.stats.requested_bytes);
        user
    }

    /// SAFETY: caller owns a still-live C allocation from this exact list.
    pub unsafe fn release(&self, user: *mut u8) {
        if user.is_null() {
            return;
        }
        let aligned = {
            let mut list = self.0.lock();
            let node = take_aligned(&mut list.aligned[aligned_bucket(user)], user);
            if let Some(node) = node.as_ref() {
                list.stats.blocks -= 1;
                list.stats.requested_bytes -= node.size as u64;
            }
            node
        };
        if let Some(node) = aligned {
            // Detachment consumes the owner. Its byte allocation and metadata
            // drop only after the C-list guard has left.
            drop(node);
            return;
        }
        let header = unsafe { user.sub(core::mem::size_of::<Header>()).cast::<Header>() };
        let (base, layout) = {
            let mut list = self.0.lock();
            unsafe {
                if (*header).previous.is_null() {
                    list.head = (*header).next;
                } else {
                    (*(*header).previous).next = (*header).next;
                }
                if !(*header).next.is_null() {
                    (*(*header).next).previous = (*header).previous;
                }
                list.stats.blocks -= 1;
                list.stats.requested_bytes -= (*header).size as u64;
                ((*header).base, (*header).layout)
            }
        };
        // The allocation's original layout remains intact until this exact
        // deallocation; no header or C alias is used afterwards.
        unsafe { dealloc(base, layout) };
    }

    pub unsafe fn resize(&self, user: *mut u8, size: usize) -> *mut u8 {
        if user.is_null() {
            return self.allocate(size, 16);
        }
        if size == 0 {
            unsafe { self.release(user) };
            return ptr::null_mut();
        }
        // Do not retain a shared header reference while insertion mutates
        // list links (the old allocation may currently be the list head).
        let (original_size, alignment) = {
            let list = self.0.lock();
            let mut link = list.aligned[aligned_bucket(user)].as_deref();
            let mut found = None;
            while let Some(node) = link {
                if node.bytes.base == user {
                    found = Some((node.size, node.bytes.layout.align()));
                    break;
                }
                link = node.next.as_deref();
            }
            // Ordinary headers' links can change during another allocation.
            // Copy their immutable layout fields under the same list guard.
            found.unwrap_or_else(|| unsafe {
                let header = &*user.sub(core::mem::size_of::<Header>()).cast::<Header>();
                (header.size, header.alignment)
            })
        };
        let replacement = self.allocate(size, alignment);
        if replacement.is_null() {
            return replacement;
        }
        unsafe {
            ptr::copy_nonoverlapping(user, replacement, cmp::min(size, original_size));
            self.release(user);
        }
        replacement
    }

    pub fn stats(&self) -> AllocationStats {
        self.0.lock().stats
    }

    /// Consume all remaining C allocations after C exit hooks have finished.
    /// No C code or outstanding borrowed operation may run after this point.
    #[cfg(any(test, target_os = "none"))]
    pub unsafe fn release_all(&self) {
        for bucket in 0..64 {
            loop {
                let node = {
                    let mut list = self.0.lock();
                    let Some(mut node) = list.aligned[bucket].take() else {
                        break;
                    };
                    list.aligned[bucket] = node.next.take();
                    list.stats.blocks -= 1;
                    list.stats.requested_bytes -= node.size as u64;
                    node
                };
                drop(node);
            }
        }
        loop {
            let head = self.0.lock().head;
            if head.is_null() {
                break;
            }
            let user = unsafe { head.cast::<u8>().add(core::mem::size_of::<Header>()) };
            unsafe { self.release(user) };
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn aligned_blocks_realloc_failure_and_unordered_release() {
        let allocations = Allocations::new();
        let first = allocations.allocate(137, 4096);
        let second = allocations.allocate(0, 16);
        assert!(!first.is_null() && !second.is_null());
        assert_eq!(first as usize % 4096, 0);
        unsafe {
            first.write_bytes(0xa5, 137);
            assert!(allocations.resize(first, usize::MAX).is_null());
            assert!((0..137).all(|i| first.add(i).read() == 0xa5));
            let grown = allocations.resize(first, 300);
            assert!(!grown.is_null());
            assert_eq!(grown as usize % 4096, 0);
            assert!((0..137).all(|i| grown.add(i).read() == 0xa5));
            allocations.release(second);
            let shrunk = allocations.resize(grown, 17);
            assert!((0..17).all(|i| shrunk.add(i).read() == 0xa5));
            assert!(allocations.resize(shrunk, 0).is_null());
        }
        assert_eq!(allocations.stats().blocks, 0);
        assert_eq!(allocations.stats().requested_bytes, 0);
    }

    #[test]
    fn rejected_layout_does_not_publish_or_allocate() {
        let allocations = Allocations::new();
        assert!(allocations.allocate(usize::MAX, 16).is_null());
        assert!(allocations.allocate(1, usize::MAX).is_null());
        assert_eq!(allocations.stats(), AllocationStats::default());
    }

    #[test]
    fn terminal_cleanup_releases_all_retained_blocks() {
        let allocations = Allocations::new();
        assert!(!allocations.allocate(32, 16).is_null());
        assert!(!allocations.allocate(4096, 4096).is_null());
        unsafe { allocations.release_all() };
        assert_eq!(allocations.stats().blocks, 0);
        assert_eq!(allocations.stats().requested_bytes, 0);
    }

    #[test]
    fn large_alignment_retains_only_requested_data_and_detaches_collision_chains() {
        let allocations = Allocations::new();
        let ordinary = allocations.allocate(83, 16);
        let mut blocks = alloc::vec::Vec::new();
        for size in 1..=129 {
            let user = allocations.allocate(size, 65536);
            assert!(!user.is_null());
            assert_eq!(user as usize % 65536, 0);
            unsafe { user.write_bytes(size as u8, size) };
            blocks.push((user, size));
        }
        {
            let list = allocations.0.lock();
            let mut retained_data = 0;
            let mut owners = 0;
            for bucket in &list.aligned {
                let mut node = bucket.as_deref();
                while let Some(owner) = node {
                    // This is the exact layout passed to Rust, with no
                    // alignment-sized prefix hidden in the retained block.
                    assert_eq!(owner.bytes.layout.size(), owner.size);
                    retained_data += owner.bytes.layout.size();
                    owners += 1;
                    node = owner.next.as_deref();
                }
            }
            assert_eq!(owners, 129);
            assert_eq!(retained_data, 129 * 130 / 2);
        }
        for (index, (user, size)) in blocks.into_iter().rev().enumerate() {
            unsafe {
                assert_eq!(*user, size as u8);
                assert_eq!(*user.add(size - 1), size as u8);
                if index % 2 == 0 {
                    allocations.release(user);
                }
            }
        }
        unsafe { allocations.release(ordinary) };
        assert_eq!(allocations.stats().blocks, 64);
        unsafe { allocations.release_all() };
        assert_eq!(allocations.stats().blocks, 0);
        assert_eq!(allocations.stats().requested_bytes, 0);
    }

    #[test]
    fn concurrent_aligned_resize_preserves_originals_on_failure() {
        let allocations = Allocations::new();
        std::thread::scope(|scope| {
            for worker in 0..4 {
                let allocations = &allocations;
                scope.spawn(move || {
                    for sequence in 0..64 {
                        let alignment = [16, 64, 128, 65536][sequence % 4];
                        let user = allocations.allocate(137, alignment);
                        assert!(!user.is_null());
                        let value = (worker * 64 + sequence) as u8;
                        unsafe {
                            user.write_bytes(value, 137);
                            assert!(allocations.resize(user, usize::MAX).is_null());
                            assert!((0..137).all(|offset| *user.add(offset) == value));
                            let replacement = allocations.resize(user, 513);
                            assert!(!replacement.is_null());
                            assert_eq!(replacement as usize % alignment, 0);
                            assert!((0..137).all(|offset| *replacement.add(offset) == value));
                            allocations.release(replacement);
                        }
                    }
                });
            }
        });
        assert_eq!(allocations.stats().blocks, 0);
        assert_eq!(allocations.stats().requested_bytes, 0);
    }
}
