//! Opt-in native fixture export. The iterator factory borrows the same captured
//! immutable catalog on every pass; no physical read, heap buffer or AML runs.
use core::fmt;

use super::{
    catalog::{
        ARENA_BYTES,
        Table,
    },
    sdt::early,
};

pub fn write<'a, I: Iterator<Item = Table<'a>>>(
    tables: impl Fn() -> I,
    mut emit: impl FnMut(fmt::Arguments<'_>) -> fmt::Result,
) -> fmt::Result {
    let mut count = 0;
    let mut total = 0usize;
    let mut dsdt = None;
    for table in tables().filter(|t| matches!(&t.signature, b"DSDT" | b"SSDT")) {
        early::table(table.bytes).map_err(|_| fmt::Error)?;
        if table.bytes[..4] != table.signature {
            return Err(fmt::Error);
        }
        if table.signature == *b"DSDT" && dsdt.replace(table).is_some() {
            return Err(fmt::Error);
        }
        count += 1;
        total = total.checked_add(table.bytes.len()).ok_or(fmt::Error)?;
        if count > 256 || total > ARENA_BYTES {
            return Err(fmt::Error);
        }
    }
    let dsdt = dsdt.ok_or(fmt::Error)?;
    emit(format_args!("KNYTOS_ACPI_CAPTURE_BEGIN count={count} bytes={total}"))?;
    let selected = core::iter::once(dsdt).chain(tables().filter(|t| t.signature == *b"SSDT"));
    for (index, table) in selected.enumerate() {
        let signature = core::str::from_utf8(&table.signature).map_err(|_| fmt::Error)?;
        emit(format_args!(
            "KNYTOS_ACPI_TABLE index={index} signature={signature} source={:#x} length={}",
            table.source,
            table.bytes.len()
        ))?;
        for (chunk, bytes) in table.bytes.chunks(32).enumerate() {
            const HEX: &[u8; 16] = b"0123456789abcdef";
            let mut output = [0; 64];
            for (index, byte) in bytes.iter().enumerate() {
                output[index * 2] = HEX[(byte >> 4) as usize];
                output[index * 2 + 1] = HEX[(byte & 15) as usize];
            }
            let output =
                core::str::from_utf8(&output[..bytes.len() * 2]).map_err(|_| fmt::Error)?;
            emit(format_args!(
                "KNYTOS_ACPI_DATA index={index} offset={} hex={output}",
                chunk * 32
            ))?;
        }
        emit(format_args!("KNYTOS_ACPI_TABLE_END index={index}"))?;
    }
    emit(format_args!("KNYTOS_ACPI_CAPTURE_END count={count} bytes={total}"))
}

#[cfg(test)]
mod tests {
    use std::{
        fmt::Write,
        string::String,
        vec::Vec,
    };

    use super::*;
    fn bytes(signature: &[u8; 4], length: usize) -> Vec<u8> {
        let mut bytes = vec![0; length];
        bytes[..4].copy_from_slice(signature);
        bytes[4..8].copy_from_slice(&(length as u32).to_le_bytes());
        bytes[9] = 0u8.wrapping_sub(bytes.iter().fold(0u8, |s, b| s.wrapping_add(*b)));
        bytes
    }
    #[test]
    fn complete_snapshot_exports_dsdt_first_and_keeps_ssdt_order() {
        let d = bytes(b"DSDT", 37);
        let s = bytes(b"SSDT", 40);
        let tables = [
            Table {
                source: 0x1000,
                signature: *b"SSDT",
                bytes: &s,
            },
            Table {
                source: 0x2000,
                signature: *b"DSDT",
                bytes: &d,
            },
            Table {
                source: 0x3000,
                signature: *b"SSDT",
                bytes: &s,
            },
        ];
        let mut output = String::new();
        write(|| tables.iter().copied(), |line| writeln!(output, "{line}")).unwrap();
        assert!(output.starts_with("KNYTOS_ACPI_CAPTURE_BEGIN count=3 bytes=117\n"));
        assert!(output.contains("index=0 signature=DSDT source=0x2000 length=37"));
        assert!(output.contains("index=1 signature=SSDT source=0x1000 length=40"));
        assert!(output.contains("index=2 signature=SSDT source=0x3000 length=40"));
        assert!(output.contains("KNYTOS_ACPI_DATA index=0 offset=32 hex=0000000000"));
        assert!(output.ends_with("KNYTOS_ACPI_CAPTURE_END count=3 bytes=117\n"));
    }
    #[test]
    fn invalid_or_duplicate_input_never_emits_a_prefix() {
        let d = bytes(b"DSDT", 36);
        let mut output = String::new();
        let t = Table {
            source: 1,
            signature: *b"DSDT",
            bytes: &d,
        };
        assert!(write(|| [t, t].into_iter(), |line| writeln!(output, "{line}")).is_err());
        assert!(output.is_empty());
        let t = Table {
            signature: *b"SSDT",
            ..t
        };
        assert!(write(|| [t].into_iter(), |line| writeln!(output, "{line}")).is_err());
        assert!(output.is_empty());
    }
    #[test]
    fn failed_sink_stops_without_completion_or_replay() {
        let d = bytes(b"DSDT", 64);
        let t = Table {
            source: 1,
            signature: *b"DSDT",
            bytes: &d,
        };
        let mut lines = Vec::new();
        assert!(
            write(
                || [t].into_iter(),
                |line| {
                    if lines.len() == 3 {
                        return Err(fmt::Error);
                    }
                    lines.push(line.to_string());
                    Ok(())
                }
            )
            .is_err()
        );
        assert_eq!(lines.len(), 3);
        assert!(!lines.iter().any(|line| line.starts_with("KNYTOS_ACPI_CAPTURE_END")));
    }
}
