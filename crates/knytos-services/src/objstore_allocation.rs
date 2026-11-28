//! Read-only planning of bounded object-store allocations.
//!
//! A plan reserves nothing. The caller must hold the same bitmap lock from
//! observation through reservation and prepare destination storage first.

use knytos_protocol_objstore::disk::{
    EMPTY_EXTENT,
    Extent,
    MAX_EXTENTS,
};

/// A complete proposal, with descriptors in increasing LBA order.
pub struct ExtentPlan {
    extents: [Extent; MAX_EXTENTS],
    len: usize,
}

impl ExtentPlan {
    pub fn extents(&self) -> &[Extent] {
        &self.extents[..self.len]
    }
}

/// Prefer the first contiguous fit; otherwise use the largest free runs.
///
/// The largest `MAX_EXTENTS` runs have maximal representable capacity: if
/// their sum cannot satisfy the request, no selection within the format's
/// descriptor budget can. Scanning and selection require only fixed storage.
/// Invalid bounds and insufficient bitmap coverage reject without mutation.
pub fn plan_extents(
    bitmap: &[u8],
    data_start: u32,
    total_blocks: u32,
    requested: u32,
) -> Option<ExtentPlan> {
    if data_start > total_blocks
        || bitmap.len() < (u64::from(total_blocks).div_ceil(8)) as usize
        || requested > total_blocks - data_start
    {
        return None;
    }
    let mut plan = ExtentPlan {
        extents: [EMPTY_EXTENT; MAX_EXTENTS],
        len: 0,
    };
    if requested == 0 {
        return Some(plan);
    }
    let used = |block: u32| bitmap[block as usize / 8] & (1 << (block % 8)) != 0;
    let mut block = data_start;
    while block < total_blocks {
        if used(block) {
            block += 1;
            continue;
        }
        let start = block;
        while block < total_blocks && block - start < requested && !used(block) {
            block += 1;
        }
        let count = block - start;
        if count >= requested {
            plan.extents[0] = Extent {
                lba: u64::from(start),
                blocks: requested,
            };
            plan.len = 1;
            return Some(plan);
        }

        // Descending size, with earlier LBAs winning ties. Keep scanning even
        // when the descriptor array is full: later runs can replace small ones.
        let position = plan.extents[..plan.len]
            .iter()
            .position(|extent| extent.blocks < count)
            .unwrap_or(plan.len);
        if position < MAX_EXTENTS {
            let last = plan.len.min(MAX_EXTENTS - 1);
            plan.extents.copy_within(position..last, position + 1);
            plan.extents[position] = Extent {
                lba: u64::from(start),
                blocks: count,
            };
            plan.len = (plan.len + 1).min(MAX_EXTENTS);
        }
    }

    let mut remaining = requested;
    let mut selected = 0;
    for extent in &mut plan.extents[..plan.len] {
        extent.blocks = extent.blocks.min(remaining);
        remaining -= extent.blocks;
        selected += 1;
        if remaining == 0 {
            plan.len = selected;
            plan.extents[..selected].sort_unstable_by_key(|extent| extent.lba);
            return Some(plan);
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use alloc::{
        vec,
        vec::Vec,
    };

    use super::*;

    fn bitmap_with_free(total: u32, runs: &[(u32, u32)]) -> Vec<u8> {
        let mut bitmap = vec![0xff; total.div_ceil(8) as usize];
        for &(start, count) in runs {
            for block in start..start + count {
                bitmap[block as usize / 8] &= !(1 << (block % 8));
            }
        }
        bitmap
    }

    fn check(bitmap: &[u8], start: u32, total: u32, requested: u32) -> Option<ExtentPlan> {
        let before = bitmap.to_vec();
        let plan = plan_extents(bitmap, start, total, requested);
        assert_eq!(bitmap, before);
        if let Some(plan) = &plan {
            assert!(plan.len <= MAX_EXTENTS);
            assert_eq!(
                plan.extents().iter().map(|e| u64::from(e.blocks)).sum::<u64>(),
                u64::from(requested)
            );
            let mut end = u64::from(start);
            for extent in plan.extents() {
                assert!(extent.blocks > 0);
                assert!(extent.lba >= end);
                end = extent.lba + u64::from(extent.blocks);
                assert!(end <= u64::from(total));
                for block in extent.lba..end {
                    assert_eq!(bitmap[block as usize / 8] & (1 << (block % 8)), 0);
                }
            }
        }
        plan
    }

    #[test]
    fn captured_november_28_bitmap_finds_later_contiguous_space() {
        let capture = include_str!(concat!(
            "../../../docs/plans/evidence/",
            "erts-console-startup/failed-combined/bitmap-analysis.json"
        ));
        let hex = capture.split("\"bitmap_hex\": \"").nth(1).unwrap().split('"').next().unwrap();
        let mut bitmap: Vec<u8> = hex
            .as_bytes()
            .chunks_exact(2)
            .map(|pair| {
                let hex = core::str::from_utf8(pair).unwrap();
                u8::from_str_radix(hex, 16).unwrap()
            })
            .collect();
        assert_eq!(bitmap.iter().map(|byte| byte.count_zeros()).sum::<u32>(), 10195);
        // The header consumes the first free block before payload planning.
        bitmap[22547 / 8] |= 1 << (22547 % 8);
        let plan = check(&bitmap, 42, 32768, 20).unwrap();
        assert_eq!(plan.len, 1);
        assert_eq!(plan.extents()[0].lba, 22593);
    }

    #[test]
    fn captured_november_26_free_runs_fit_after_header_reservation() {
        // Retained free-run summary; the original disk capture is unavailable.
        // docs/plans/evidence/erts-mutex-adapter/failed-combined/summary.json
        let runs = [
            (21486, 1),
            (21492, 1),
            (21497, 2),
            (21500, 1),
            (21502, 1),
            (21504, 1),
            (21506, 1),
            (21508, 1),
            (21511, 1),
            (21513, 1),
            (21515, 1),
            (21517, 1),
            (21519, 2),
            (21522, 1),
            (21524, 1),
            (21526, 1),
            (21529, 1),
            (21531, 11237),
        ];
        let mut bitmap = bitmap_with_free(32768, &runs);
        assert_eq!(bitmap.iter().map(|byte| byte.count_zeros()).sum::<u32>(), 11256);
        bitmap[21486 / 8] |= 1 << (21486 % 8);
        let plan = check(&bitmap, 42, 32768, 19).unwrap();
        assert_eq!(plan.len, 1);
        assert_eq!(plan.extents()[0].lba, 21531);
    }

    #[test]
    fn later_fragments_replace_small_runs_and_preserve_lba_order() {
        let mut runs: Vec<_> = (1..=20).map(|i| (i * 2, 1)).collect();
        runs.extend([(50, 7), (60, 8)]);
        let bitmap = bitmap_with_free(80, &runs);
        let plan = check(&bitmap, 1, 80, 14).unwrap();
        assert_eq!(plan.len, 2);
        assert_eq!((plan.extents()[0].lba, plan.extents()[0].blocks), (50, 6));
        assert_eq!((plan.extents()[1].lba, plan.extents()[1].blocks), (60, 8));
    }

    #[test]
    fn descriptor_limit_rejection_and_exact_boundary() {
        let runs: Vec<_> = (1..=17).map(|i| (i * 2, 1)).collect();
        let bitmap = bitmap_with_free(40, &runs);
        assert!(check(&bitmap, 1, 40, 17).is_none());
        let plan = check(&bitmap, 1, 40, 16).unwrap();
        assert_eq!(plan.len, MAX_EXTENTS);
        assert_eq!(plan.extents().last().unwrap().lba, 32);
    }

    #[test]
    fn empty_requests_bounds_metadata_and_bitmap_padding() {
        assert_eq!(check(&[], 0, 0, 0).unwrap().len, 0);
        assert!(plan_extents(&[], 0, 1, 0).is_none());
        assert!(plan_extents(&[0], 2, 1, 0).is_none());
        assert!(check(&[0], 5, 7, 3).is_none());
        let plan = check(&[0], 5, 7, 2).unwrap();
        assert_eq!(plan.extents()[0].lba, 5);
        assert!(check(&[0xff], 0, 8, 1).is_none());
    }

    #[test]
    fn fragmented_maps_match_independent_capacity_oracle() {
        let mut state = 0x91ed_a417_430d_15cfu64;
        for _ in 0..256 {
            let mut bitmap = [0u8; 32];
            for byte in &mut bitmap {
                state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
                *byte = (state >> 32) as u8;
            }
            let start = 5;
            let total = 253;
            // Independent oracle: materialize all run lengths and sort them.
            let mut runs = Vec::new();
            let mut length = 0;
            for block in start..total {
                if bitmap[block / 8] & (1 << (block % 8)) == 0 {
                    length += 1;
                } else if length != 0 {
                    runs.push(length);
                    length = 0;
                }
            }
            if length != 0 {
                runs.push(length);
            }
            runs.sort_unstable_by(|a, b| b.cmp(a));
            let capacity: u32 = runs.iter().take(MAX_EXTENTS).sum();
            for requested in 0..=capacity + 1 {
                let result = check(&bitmap, start as u32, total as u32, requested);
                assert_eq!(result.is_some(), requested <= capacity);
                if let Some(plan) = result {
                    let minimum = if requested == 0 {
                        0
                    } else {
                        let mut sum = 0;
                        runs.iter()
                            .position(|length| {
                                sum += length;
                                sum >= requested
                            })
                            .unwrap()
                            + 1
                    };
                    assert_eq!(plan.len, minimum);
                }
            }
        }
    }
}
