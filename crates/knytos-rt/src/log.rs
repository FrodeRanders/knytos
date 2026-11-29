//! Convenient serial logging for EL0 programs.
//!
//! Wraps the [`knytos_syscall::el0_log_str`] syscall behind a [`logln!`]
//! macro, so services can emit human-readable lines without packing bytes
//! into raw numbers. Output is rendered on the kernel serial log as
//! `[EL0 LOG] lp=.. asid=.. <text>`.
//! Optional [`log_event!`](crate::log_event) records add a level and log ID to
//! that text. These application fields do not replace the kernel's identity.

const CAPACITY: usize = 256;
const TRUNCATED: &[u8] = b" [truncated]";

/// Diagnostic severity. Filtering and remote routing are separate facilities.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Level {
    Trace,
    Debug,
    Info,
    Warn,
    Error,
    Fatal,
}

impl Level {
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Trace => "TRACE",
            Self::Debug => "DEBUG",
            Self::Info => "INFO",
            Self::Warn => "WARN",
            Self::Error => "ERROR",
            Self::Fatal => "FATAL",
        }
    }
}

/// A bounded application logger namespace, not a file path or authority.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct LogId<'a>(&'a str);

impl<'a> LogId<'a> {
    /// Accept 1–48 ASCII letters/digits/dots/underscores/hyphens, starting
    /// with a letter or digit. Delimiters and control characters reject.
    pub const fn new(text: &'a str) -> Option<Self> {
        let bytes = text.as_bytes();
        if bytes.is_empty() || bytes.len() > 48 || !bytes[0].is_ascii_alphanumeric() {
            return None;
        }
        let mut index = 0;
        while index < bytes.len() {
            if !bytes[index].is_ascii_alphanumeric() && !matches!(bytes[index], b'.' | b'_' | b'-')
            {
                return None;
            }
            index += 1;
        }
        Some(Self(text))
    }

    pub const fn as_str(self) -> &'a str {
        self.0
    }
}

/// A fixed-capacity, `core::fmt::Write`-compatible buffer that a [`logln!`]
/// invocation formats into before flushing to the kernel log.
pub struct LogBuffer {
    buffer: [u8; CAPACITY],
    len: usize,
    truncated: bool,
}

impl LogBuffer {
    /// Create an empty log buffer.
    pub const fn new() -> Self {
        Self {
            buffer: [0; CAPACITY],
            len: 0,
            truncated: false,
        }
    }

    fn as_slice(&self) -> &[u8] {
        &self.buffer[..self.len]
    }

    pub const fn is_truncated(&self) -> bool {
        self.truncated
    }

    fn mark_truncated(&mut self) {
        let mut end = self.len.min(CAPACITY - TRUNCATED.len());
        // All previous writes ended at a UTF-8 boundary. If the marker needs
        // space inside that prefix, back up over continuation bytes.
        while end > 0 && end < self.len && self.buffer[end] & 0xc0 == 0x80 {
            end -= 1;
        }
        self.buffer[end..end + TRUNCATED.len()].copy_from_slice(TRUNCATED);
        self.len = end + TRUNCATED.len();
        self.truncated = true;
    }
}

impl Default for LogBuffer {
    fn default() -> Self {
        Self::new()
    }
}

impl core::fmt::Write for LogBuffer {
    fn write_str(&mut self, text: &str) -> core::fmt::Result {
        if self.truncated {
            return Ok(());
        }
        let bytes = text.as_bytes();
        let mut copied = bytes.len().min(CAPACITY - self.len);
        while !text.is_char_boundary(copied) {
            copied -= 1;
        }
        self.buffer[self.len..self.len + copied].copy_from_slice(&bytes[..copied]);
        self.len += copied;
        if copied < bytes.len() {
            self.mark_truncated();
        }
        Ok(())
    }
}

/// Flush a filled [`LogBuffer`] to the kernel serial log.
pub fn flush(buffer: &LogBuffer) {
    knytos_syscall::el0_log_str(buffer.as_slice().as_ptr(), buffer.len);
}

fn event_buffer(level: Level, id: LogId<'_>, arguments: core::fmt::Arguments<'_>) -> LogBuffer {
    use core::fmt::Write;
    let mut buffer = LogBuffer::new();
    let _ = core::write!(&mut buffer, "[log level={} id={}] ", level.as_str(), id.as_str());
    let _ = buffer.write_fmt(arguments);
    buffer
}

/// Emit one bounded, allocation-free record through the existing console ABI.
/// The level/log ID are application metadata; no routing or persistence is
/// implied. A truncated record remains valid UTF-8 and carries an explicit mark.
/// Returns whether the emitted text was truncated; this is no delivery receipt.
pub fn event(level: Level, id: LogId<'_>, arguments: core::fmt::Arguments<'_>) -> bool {
    let buffer = event_buffer(level, id, arguments);
    flush(&buffer);
    buffer.is_truncated()
}

/// Emit a record with a compile-time-validated literal log ID.
///
/// ```ignore
/// knytos_rt::log_event!(knytos_rt::log::Level::Info, "orders.payment", "accepted {}", order);
/// ```
#[macro_export]
macro_rules! log_event {
    ($level:expr, $id:literal, $($arg:tt)*) => {{
        const LOG_ID: $crate::log::LogId<'static> = match $crate::log::LogId::new($id) {
            Some(id) => id,
            None => ::core::panic!("invalid log ID"),
        };
        $crate::log::event($level, LOG_ID, ::core::format_args!($($arg)*));
    }};
}

/// Format a message and emit it as a single serial log line.
///
/// The kernel appends the trailing newline, so callers do not include one.
#[macro_export]
macro_rules! logln {
    ($($arg:tt)*) => {{
        use core::fmt::Write;
        let mut buffer = $crate::log::LogBuffer::new();
        let _ = core::write!(&mut buffer, $($arg)*);
        $crate::log::flush(&buffer);
    }};
}

#[cfg(test)]
mod tests {
    use core::fmt::Write;

    use super::*;

    #[test]
    fn exact_capacity_only_marks_actual_loss() {
        let mut buffer = LogBuffer::new();
        for _ in 0..CAPACITY {
            buffer.write_str("a").unwrap();
        }
        buffer.write_str("").unwrap();
        assert!(!buffer.is_truncated() && buffer.as_slice().len() == CAPACITY);
        buffer.write_str("b").unwrap();
        assert!(buffer.is_truncated() && buffer.as_slice().ends_with(TRUNCATED));
        let saved = buffer.buffer;
        buffer.write_str("discarded").unwrap();
        assert_eq!(buffer.buffer, saved);
    }

    #[test]
    fn truncation_preserves_utf8_at_every_remaining_length() {
        for prefix in 0..=CAPACITY {
            for character in ["é", "€", "🦀"] {
                let mut buffer = LogBuffer::new();
                for _ in 0..prefix {
                    buffer.write_str("a").unwrap();
                }
                for _ in 0..CAPACITY {
                    buffer.write_str(character).unwrap();
                }
                let bytes = buffer.as_slice();
                assert!(buffer.is_truncated() && bytes.len() <= CAPACITY);
                assert!(core::str::from_utf8(bytes).unwrap().ends_with(" [truncated]"));
            }
        }
    }

    #[test]
    fn marker_can_cut_an_existing_multibyte_prefix() {
        let mut buffer = LogBuffer::new();
        for _ in 0..85 {
            buffer.write_str("€").unwrap();
        }
        assert_eq!(buffer.as_slice().len(), 255);
        buffer.write_str("€").unwrap();
        assert_eq!(buffer.as_slice().len(), 255);
        assert!(core::str::from_utf8(buffer.as_slice()).is_ok());
        assert!(buffer.as_slice().ends_with(TRUNCATED));
    }

    #[test]
    fn log_ids_reject_record_delimiters_and_unbounded_names() {
        for invalid in ["", ".", "../log", "with space", "x]", "x\n", "é", "a/b"] {
            assert!(LogId::new(invalid).is_none());
        }
        assert!(LogId::new("a_b-c.d1").is_some());
        assert!(LogId::new("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa").is_some());
        assert!(LogId::new("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa").is_none());
    }

    #[test]
    fn structured_record_has_distinct_level_and_logger_fields() {
        let id = LogId::new("observe.history").unwrap();
        let buffer = event_buffer(Level::Info, id, format_args!("retained {}", 42));
        assert_eq!(buffer.as_slice(), b"[log level=INFO id=observe.history] retained 42");
        assert!(!buffer.is_truncated());
        for (level, expected) in [
            (Level::Trace, "TRACE"),
            (Level::Debug, "DEBUG"),
            (Level::Info, "INFO"),
            (Level::Warn, "WARN"),
            (Level::Error, "ERROR"),
            (Level::Fatal, "FATAL"),
        ] {
            assert_eq!(level.as_str(), expected);
        }
    }
}
